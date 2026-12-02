"""Local image-to-SVG workbench with one resident Metal model and a FIFO queue."""
import asyncio
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
import fcntl
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import sys
import threading
import time
from urllib.parse import unquote
from uuid import uuid4
from typing import Annotated
from xml.etree.ElementTree import ParseError

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
import mlx.core as mx
from PIL import Image, UnidentifiedImageError
from starlette.middleware.trustedhost import TrustedHostMiddleware
from unlimited_svg_mlx.model import prepare_image
import uvicorn

from inference import GenerationStopped, load_model, run_generation
from telemetry import SystemSampler

ROOT = Path(__file__).resolve().parent
MAX_BYTES = 32 * 1024 * 1024
RESOLUTION = 2048
log = logging.getLogger("uvicorn.error")


def input_image(data):
    image = Image.open(BytesIO(data))
    if image.width * image.height > 40_000_000:
        image.close()
        raise HTTPException(413, "Image exceeds 40 megapixels.")
    return image


def prepare(data):
    try:
        with input_image(data) as image:
            width, height = image.size
            if image.getexif().get(274) in (5, 6, 7, 8):
                width, height = height, width
            square = prepare_image(image)
            buffer = BytesIO()
            square.save(buffer, format="PNG", compress_level=2)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ValueError) as exc:
        raise HTTPException(422, "Could not read the image.") from exc
    # Match the dimensions and rounding used by the pinned upstream prepare_image.
    scale = RESOLUTION / max(width, height)
    w, h = max(1, round(width * scale)), max(1, round(height * scale))
    box = [round((RESOLUTION - w) / 2), round((RESOLUTION - h) / 2), w, h]
    return Response(buffer.getvalue(), media_type="image/png", headers={
        "X-Source-Width": str(width), "X-Source-Height": str(height),
        "X-Content-Box": " ".join(map(str, box)), "Cache-Control": "no-store",
    })


@dataclass(eq=False)
class Job:
    data: bytes
    options: dict
    name: str
    id: str = field(default_factory=lambda: uuid4().hex)
    submitted: float = field(default_factory=time.monotonic)
    started: float = 0
    tokens: int = 0
    phase: str = "queued"
    cancel: threading.Event = field(default_factory=threading.Event)
    events: asyncio.Queue = field(default_factory=asyncio.Queue)
    svg: str = ""
    error_status: int = 422
    position: int = 0


class ModelQueue:
    """Queue ownership and position updates live on the HTTP event loop."""

    def __init__(self, executor, model):
        self.executor = executor
        self.model = model
        self.waiting = deque()
        self.active = None
        self.worker = None

    def submit(self, data, options, filename=None):
        name = (filename or "").replace("\\", "/").rsplit("/", 1)[-1]
        name = "".join(char for char in name if char.isprintable()).strip()[:200]
        job = Job(data, options, name if name not in ("", ".", "..") else "Input image")
        self.waiting.append(job)
        if self.active is None:
            self.start_next()
        else:
            self.update_positions()
        return job

    def update_positions(self):
        for position, job in enumerate(self.waiting, start=1):
            if job.position != position:
                job.position = position
                job.events.put_nowait({"stage": "queued", "position": position})

    def start_next(self):
        if self.waiting:
            self.active = self.waiting.popleft()
            self.active.started = time.monotonic()
            self.active.position = 0
            self.active.phase = "preparing"
            self.worker = asyncio.create_task(self.run(self.active))
            self.update_positions()

    def current(self):
        if self.active is not None:
            yield self.active
        yield from self.waiting

    def snapshot(self):
        now = time.monotonic()
        return [{
            "id": job.id, "name": job.name, "phase": job.phase,
            "status": "cancelling" if job.cancel.is_set() else "running" if self.active is job else "queued",
            "position": job.position, "tokens": job.tokens,
            "seconds": round(now - (job.started or job.submitted), 2),
        } for job in self.current()]

    def cancel(self, job):
        if job is not self.active and job not in self.waiting:
            return "finished"
        if not job.cancel.is_set():
            job.cancel.set()
            job.events.put_nowait({"finish": "cancelled", "cancelled": True, "completion_tokens": job.tokens})
        if job is self.active:
            return "cancelling"
        self.waiting.remove(job)
        job.data = b""
        self.update_positions()
        return "cancelled"

    async def run(self, job):
        loop = asyncio.get_running_loop()

        def record(item):
            if job.cancel.is_set():
                return
            if item.get("stage") == "prefill":
                job.phase = "prefill"
            if "completion_tokens" in item:
                job.tokens = item["completion_tokens"]
                if job.tokens:
                    job.phase = "decoding"
            job.events.put_nowait(item)

        def convert():
            def emit(item):
                loop.call_soon_threadsafe(record, item)
            if job.cancel.is_set():
                raise GenerationStopped()
            with input_image(job.data) as image:
                job.data = b""
                return run_generation(self.model, image, cancel=job.cancel, emit=emit, **job.options)

        try:
            job.svg, usage = await loop.run_in_executor(self.executor, convert)
            if job.cancel.is_set():
                return
            finish = {"finish": "stop", "usage": usage}
            if usage.get("repaired"):
                finish["svg"] = job.svg
            job.events.put_nowait(finish)
            log.info("Generated %d tokens in %.2fs (decode %.1f tok/s)", usage["completion_tokens"],
                     usage["seconds"], usage["decode_tps"])
        except GenerationStopped:
            if not job.cancel.is_set():
                self.cancel(job)
        except HTTPException as exc:
            job.error_status = exc.status_code
            job.events.put_nowait({"error": exc.detail})
        except (UnidentifiedImageError, OSError, ValueError, ParseError, Image.DecompressionBombError) as exc:
            job.events.put_nowait({"error": str(exc)})
        except Exception:
            log.exception("Model generation failed")
            job.error_status = 500
            job.events.put_nowait({"error": "Local inference failed. See the server log."})
        finally:
            # A cancelled request retains the GPU slot until decoding actually exits.
            self.active = self.worker = None
            self.start_next()

    async def records(self, request, job):
        loop = asyncio.get_running_loop()
        next_check = 0
        try:
            while True:
                if loop.time() >= next_check:
                    if await request.is_disconnected():
                        return
                    next_check = loop.time() + 0.25
                try:
                    item = await asyncio.wait_for(job.events.get(), timeout=0.25)
                except TimeoutError:
                    continue
                yield item
                if "finish" in item or "error" in item:
                    return
        finally:
            self.cancel(job)


class TelemetryHistory:
    """Combine OS counters and token readbacks once per second for all open tabs."""

    def __init__(self, queue):
        self.queue = queue
        self.samples = deque(maxlen=120)
        self.previous = None
        self.last_tick = 0
        self.memory_label = "GPU memory"
        self.gpu_label = "GPU utilization"
        self.stop = asyncio.Event()

    def append(self, counters, tick, timestamp):
        job = self.queue.active
        job_id = job.id if job else None
        tokens = job.tokens if job else 0
        rate = None
        if not job:
            stage, rate = "idle", 0.0
        else:
            stage = "cancelling" if job.cancel.is_set() else job.phase
            if self.previous and self.previous["job_id"] == job_id and tick > self.last_tick:
                rate = round((tokens - self.previous["tokens"]) / (tick - self.last_tick), 2)
        point = {
            "t": timestamp, "cpu_pct": counters.get("cpu_percent"), "gpu_pct": counters.get("gpu_percent"),
            "gpu_used_bytes": counters.get("gpu_in_use_bytes"), "ram_total_bytes": counters.get("total_memory_bytes"),
            "job_id": job_id, "tokens": tokens, "tok_s": rate, "stage": stage,
        }
        self.memory_label = counters.get("gpu_memory_label") or self.memory_label
        self.gpu_label = counters.get("gpu_percent_label") or self.gpu_label
        self.samples.append(point)
        self.previous, self.last_tick = point, tick

    async def collect(self, sampler):
        while not self.stop.is_set():
            started = time.monotonic()
            try:
                counters = await asyncio.to_thread(sampler.sample)
            except Exception:
                log.exception("Hardware counters unavailable")
                counters = {}
            self.append(counters, time.monotonic(), time.time())
            delay = max(0.01, 1.0 - (time.monotonic() - started))
            try:
                await asyncio.wait_for(self.stop.wait(), timeout=delay)
            except TimeoutError:
                pass

    def snapshot(self):
        return {"samples": list(self.samples), "interval_seconds": 1,
                "gpu_memory_label": self.memory_label, "gpu_percent_label": self.gpu_label}


@asynccontextmanager
async def lifespan(app):
    cache = Path.home() / "Library/Caches/unlimited-svg-mac"
    cache.mkdir(parents=True, exist_ok=True)
    with (cache / "service.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("A model service is already running. Use its page or wait for it to exit.") from exc
        with ThreadPoolExecutor(1, thread_name_prefix="metal") as executor:
            model = await asyncio.get_running_loop().run_in_executor(executor, load_model, sys.argv[1])
            queue = ModelQueue(executor, model)
            app.state.queue = queue
            history = app.state.telemetry = TelemetryHistory(queue)
            sampler = SystemSampler()
            sampling = asyncio.create_task(history.collect(sampler))
            log.info("Unlimited-SVG BF16 ready")
            try:
                yield
            finally:
                history.stop.set()
                await sampling
                sampler.close()
                for job in list(queue.waiting):
                    queue.cancel(job)
                if queue.active:
                    queue.cancel(queue.active)
                    await queue.worker


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
app.mount("/assets", StaticFiles(directory=ROOT / "assets", check_dir=False), name="assets")
app.mount("/examples", StaticFiles(directory=ROOT / "examples"), name="examples")


@app.get("/")
async def index():
    return FileResponse(ROOT / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/health")
@app.get("/api/status")
async def health():
    queue = app.state.queue
    return {"model": "baidu/Unlimited-SVG", "precision": "bf16", "device": mx.device_info()["device_name"],
            "online": True, "busy": queue.active is not None, "queued": len(queue.waiting)}


def local_request(request: Request):
    if request.headers.get("x-unlimited-svg") != "1":
        raise HTTPException(403, "Submit this request from the local workbench.")


@app.get("/api/telemetry")
async def telemetry(response: Response):
    response.headers["Cache-Control"] = "no-store"
    return app.state.telemetry.snapshot()


@app.get("/api/jobs")
async def jobs(response: Response):
    response.headers["Cache-Control"] = "no-store"
    return {"jobs": app.state.queue.snapshot()}


@app.post("/api/jobs/{job_id}/cancel", dependencies=[Depends(local_request)])
async def cancel_job(job_id: str):
    queue = app.state.queue
    for job in queue.current():
        if job.id == job_id:
            return {"status": queue.cancel(job)}
    return {"status": "finished"}


async def upload(image: Annotated[UploadFile, File()], resolution: Annotated[int, Form()] = RESOLUTION):
    try:
        if resolution != RESOLUTION:
            raise HTTPException(422, "Model input must be 2048 × 2048.")
        data = await image.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise HTTPException(413, "Image exceeds 32 MB.")
        return data, image.filename
    finally:
        await image.close()


@app.post("/api/prepare", dependencies=[Depends(local_request)])
async def prepare_endpoint(payload: Annotated[tuple[bytes, str | None], Depends(upload)]):
    return await asyncio.to_thread(prepare, payload[0])


class JobStream(StreamingResponse):
    """Cancel even when sending headers or a chunk fails before iterator cleanup."""

    def __init__(self, request, queue, job):
        self.queue, self.job = queue, job

        async def lines():
            async for item in queue.records(request, job):
                yield json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n"

        super().__init__(lines(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store", "X-Job-ID": job.id})

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.queue.cancel(self.job)


@app.post("/api/generate", dependencies=[Depends(local_request)])
async def stream(request: Request, payload: Annotated[tuple[bytes, str | None], Depends(upload)],
                 filename: Annotated[str | None, Form()] = None,
                 temperature: Annotated[float, Form(ge=0, le=2)] = 0,
                 top_p: Annotated[float, Form(gt=0, le=1)] = 1,
                 top_k: Annotated[int, Form(ge=-1)] = 0,
                 repetition_penalty: Annotated[float, Form(gt=0, allow_inf_nan=False)] = 1):
    queue = app.state.queue
    data, upload_name = payload
    job = queue.submit(data, dict(temperature=temperature, top_p=top_p, top_k=top_k,
                                  repetition_penalty=repetition_penalty), filename or upload_name)
    return JobStream(request, queue, job)


@app.post("/generate", dependencies=[Depends(local_request)])
async def generate(request: Request):
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "Image exceeds 32 MB.")
        data.extend(chunk)
    queue = app.state.queue
    filename = request.query_params.get("filename") or unquote(request.headers.get("x-input-name", ""))
    job = queue.submit(data, {}, filename)
    async for item in queue.records(request, job):
        if item.get("cancelled"):
            raise HTTPException(410, "Generation cancelled.")
        if "error" in item:
            raise HTTPException(job.error_status, item["error"])
        if "finish" in item:
            usage = item["usage"]
            return Response(job.svg, media_type="image/svg+xml", headers={
                "Content-Disposition": 'attachment; filename="vector.svg"',
                "Content-Security-Policy": "sandbox; default-src 'none'; style-src 'unsafe-inline'",
                "Cache-Control": "no-store",
                "X-Output-Tokens": str(usage["completion_tokens"]),
                "X-Generation-Seconds": f'{usage["seconds"]:.4f}',
                "X-Generation-TPS": f'{usage["generation_tps"]:.2f}',
                "X-First-Token-Seconds": f'{usage["first_token_seconds"]:.4f}',
                "X-Decode-TPS": f'{usage["decode_tps"]:.2f}',
            })
    return Response(status_code=499)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("SVG_PORT", "7861")),
                timeout_graceful_shutdown=5)
