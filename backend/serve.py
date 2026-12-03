"""Local image-to-SVG workbench with one resident Metal model and a FIFO queue."""
import asyncio
from collections import deque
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

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps, UnidentifiedImageError
from starlette.middleware.trustedhost import TrustedHostMiddleware
import uvicorn

from backend.checkpoint import VARIANTS, is_installed, verify_existing
from backend.model_service import CACHE, MAX_BYTES, JobError, ModelService, WorkerUnavailable, open_bitmap
from backend.telemetry import SystemSampler

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
RESOLUTION = 2048
log = logging.getLogger("uvicorn.error")


def prepare(data):
    try:
        with open_bitmap(data) as image:
            # Match the pinned encoder's EXIF correction, white alpha and gray padding.
            rgb = ImageOps.exif_transpose(image)
            if rgb.mode != "RGB":
                rgba = rgb.convert("RGBA")
                rgb = Image.new("RGB", rgba.size, "white")
                rgb.paste(rgba, mask=rgba.getchannel("A"))
            width, height = rgb.size
            scale = RESOLUTION / max(width, height)
            w, h = max(1, round(width * scale)), max(1, round(height * scale))
            left, top = round((RESOLUTION - w) / 2), round((RESOLUTION - h) / 2)
            fitted = rgb.resize((w, h), Image.Resampling.BICUBIC) if (w, h) != rgb.size else rgb
            square = Image.new("RGB", (RESOLUTION, RESOLUTION), (127, 127, 127))
            square.paste(fitted, (left, top))
            buffer = BytesIO()
            square.save(buffer, format="PNG", compress_level=2)
    except JobError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ValueError) as exc:
        raise HTTPException(422, "Could not read the image.") from exc
    box = [left, top, w, h]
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

    def __init__(self, model):
        self.switch_task = None
        self.target = None
        self.error = None
        self.stopping = False
        self.model = model
        self.loaded_path = None
        self.loaded_precision = None
        self.exit_watcher = None
        self.can_restart = True
        self.recovering = False
        self.waiting = deque()
        self.active = None
        self.worker = None

    def submit(self, data, options, filename=None, precision=None):
        if self.stopping or (self.switch_task is not None and not self.recovering):
            raise HTTPException(409, "The model is changing. Wait for it to be ready.")
        if not self.model.ready and not self.recovering:
            if self.loaded_precision and self.can_restart and self.active is None:
                self.recover()
            else:
                raise HTTPException(503, "The model is offline. Select an installed weight version.")
        selected = self.loaded_precision if self.recovering else self.model.precision
        if precision is not None and precision != selected:
            raise HTTPException(409, "The active weight version changed. Retry with the selected version.")
        name = (filename or "").replace("\\", "/").rsplit("/", 1)[-1]
        name = "".join(char for char in name if char.isprintable()).strip()[:200]
        job = Job(data, options, name if name not in ("", ".", "..") else "Input image")
        self.waiting.append(job)
        self.start_next()
        return job

    def update_positions(self):
        for position, job in enumerate(self.waiting, start=1):
            if job.position != position:
                job.position = position
                job.events.put_nowait({"stage": "queued", "position": position})

    def start_next(self):
        if self.waiting and self.active is None and not self.stopping and self.switch_task is None and self.model.ready:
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
            self.model.cancel(job.id)
            return "cancelling"
        self.waiting.remove(job)
        job.data = b""
        self.update_positions()
        return "cancelled"

    async def run(self, job):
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

        try:
            if job.cancel.is_set():
                return
            data, job.data = job.data, b""
            job.svg, usage = await self.model.generate(job.id, data, job.options, record)
            self.can_restart = True
            if job.cancel.is_set():
                return
            finish = {"finish": "stop", "usage": usage}
            if usage.get("repaired"):
                finish["svg"] = job.svg
            job.events.put_nowait(finish)
            log.info("Generated %d tokens in %.2fs (decode %.1f tok/s)", usage["completion_tokens"],
                     usage["seconds"], usage["decode_tps"])
        except JobError as exc:
            if not job.cancel.is_set():
                job.error_status = exc.status
                job.events.put_nowait({"error": str(exc)})
        except WorkerUnavailable as exc:
            if not job.cancel.is_set():
                job.error_status = 503
                job.events.put_nowait({"error": f"{exc} The interrupted image must be submitted again."})
            if not self.stopping:
                await self.model.close()
        except Exception:
            if not job.cancel.is_set():
                log.exception("Model generation failed")
                job.error_status = 503
                job.events.put_nowait({"error": "Model worker unavailable. Select the weights again to restart."})
        finally:
            # A cancelled request retains the GPU slot until decoding actually exits.
            self.active = self.worker = None
            if self.model.ready:
                self.start_next()
            elif not self.stopping:
                self.recover()

    async def watch_exit(self, process):
        await process.wait()
        if process is self.model.process and self.active is None and self.switch_task is None and not self.stopping:
            self.recover()

    def recover(self):
        if self.switch_task is not None or self.stopping:
            return
        if self.loaded_precision and self.can_restart:
            # Re-arm after a successful generation or an explicit model selection.
            self.can_restart = False
            self.recovering = True
            self.target = self.loaded_precision
            self.error = None
            log.warning("Model worker stopped unexpectedly; reloading %s", self.target)
            self.switch_task = asyncio.create_task(self.replace_model(self.target, self.loaded_path))
            return
        self.error = self.error or "The model worker stopped again. Select the weights to restart it."
        while self.waiting:
            job = self.waiting.popleft()
            job.data = b""
            job.error_status = 503
            job.events.put_nowait({"error": self.error})

    def model_status(self):
        ready = self.model.ready
        return {
            "active": self.model.precision if ready else None,
            "state": "switching" if self.switch_task is not None else "ready" if ready else "offline",
            "target": self.target,
            "device": self.model.device if ready else None,
            "busy": bool(self.active or self.waiting),
            "worker_pid": self.model.process.pid if ready else None,
            "error": self.error,
            "models": [{"id": key, "label": entry.label, "installed": is_installed(key)}
                       for key, entry in VARIANTS.items()],
        }

    def begin_switch(self, precision, startup_path=None):
        if precision not in VARIANTS:
            raise HTTPException(404, "Unknown weight version.")
        if self.switch_task is not None or self.stopping:
            raise HTTPException(409, "A model change is already in progress.")
        if self.model.ready and self.model.precision == precision:
            return None
        if self.active or self.waiting:
            raise HTTPException(409, "Finish or cancel queued and active jobs before switching weights.")
        if startup_path is None and not is_installed(precision):
            raise HTTPException(409, f"Install {VARIANTS[precision].label} before switching to it.")
        self.target = precision
        self.can_restart = True
        self.error = None
        self.switch_task = asyncio.create_task(self.replace_model(precision, startup_path))
        return self.switch_task

    async def replace_model(self, precision, startup_path):
        previous = self.model.precision if self.model.ready and not self.recovering else None
        previous_path = self.loaded_path
        try:
            path = startup_path or await asyncio.to_thread(verify_existing, precision)
            await self.model.close()
            await self.model.start(precision, path)
            self.loaded_path = path
            self.loaded_precision = precision
        except Exception as exc:
            self.error = str(exc)
            log.exception("Could not switch to %s", precision)
            # A failed download/verification leaves the previous process intact.
            if previous and not self.model.ready and not self.stopping:
                try:
                    await self.model.start(previous, previous_path)
                except Exception as rollback:
                    self.error += f" Previous model could not restart: {rollback}"
                    log.exception("Could not restore %s", previous)
        finally:
            self.target = self.switch_task = None
            self.recovering = False
        if not self.stopping:
            if self.model.ready:
                if self.exit_watcher is not None:
                    self.exit_watcher.cancel()
                self.exit_watcher = asyncio.create_task(self.watch_exit(self.model.process))
                self.start_next()
            else:
                if self.error:
                    self.can_restart = False
                self.recover()
        return self.model_status()

    async def close(self):
        self.stopping = True
        if self.exit_watcher is not None:
            self.exit_watcher.cancel()
            await asyncio.gather(self.exit_watcher, return_exceptions=True)
        for job in list(self.waiting):
            self.cancel(job)
        running = self.worker
        if self.active:
            self.cancel(self.active)
        if self.switch_task:
            self.switch_task.cancel()
            await asyncio.gather(self.switch_task, return_exceptions=True)
        await self.model.close()
        if running:
            await running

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
    CACHE.mkdir(parents=True, exist_ok=True)
    with (CACHE / "service.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("A model service is already running. Use its page or wait for it to exit.") from exc
        lock.seek(0)
        lock.truncate()
        lock.write(f"port={int(os.environ.get('SVG_PORT', '7861'))}\n")
        lock.flush()
        queue = ModelQueue(ModelService())
        app.state.queue = queue
        history = app.state.telemetry = TelemetryHistory(queue)
        sampler = SystemSampler()
        sampling = asyncio.create_task(history.collect(sampler))
        try:
            initial = app.state.initial_precision
            if os.environ.get("SVG_LAZY_LOAD") != "1" and (app.state.initial_path or is_installed(initial)):
                queue.begin_switch(initial, app.state.initial_path)
            yield
        finally:
            await queue.close()
            history.stop.set()
            await sampling
            sampler.close()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.state.initial_precision = os.environ.get("SVG_PRECISION", "bf16")
app.state.initial_path = None
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
app.mount("/assets", StaticFiles(directory=FRONTEND / "assets", check_dir=False), name="assets")
app.mount("/examples", StaticFiles(directory=ROOT / "examples"), name="examples")


@app.get("/")
async def index():
    return FileResponse(FRONTEND / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/health")
@app.get("/api/status")
async def health():
    queue = app.state.queue
    model = queue.model
    return {"model": "baidu/Unlimited-SVG", "precision": model.precision if model.ready else None,
            "device": model.device if model.ready else None, "online": model.ready and queue.switch_task is None,
            "busy": queue.active is not None, "queued": len(queue.waiting),
            "state": "switching" if queue.switch_task else "ready" if model.ready else "offline",
            "worker_pid": model.process.pid if model.ready else None}


def local_request(request: Request):
    if request.headers.get("x-unlimited-svg") != "1":
        raise HTTPException(403, "Submit this request from the local workbench.")


@app.post("/api/edit", dependencies=[Depends(local_request)])
async def edit_component(request: Request):
    from xml.etree.ElementTree import ParseError
    from backend.svg_edit import edit

    payload = bytearray()
    async for chunk in request.stream():
        if len(payload) + len(chunk) > 2 * 1024 * 1024:
            raise HTTPException(413, "SVG exceeds the edit size limit.")
        payload.extend(chunk)
    try:
        data = json.loads(payload)
        if not isinstance(data, dict):
            raise ValueError("Expected an SVG and an edit instruction.")
        source, instruction = data.get("svg"), data.get("instruction")
        if not isinstance(source, str) or not isinstance(instruction, str) or not 0 < len(instruction.strip()) <= 512:
            raise ValueError("Enter an edit instruction of up to 512 characters.")
        return await asyncio.to_thread(edit, source, instruction.strip())
    except (ValueError, ParseError, RecursionError) as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/models")
async def list_models(response: Response):
    response.headers["Cache-Control"] = "no-store"
    return app.state.queue.model_status()


@app.post("/api/models/{precision}", dependencies=[Depends(local_request)])
async def switch_model(precision: str):
    queue = app.state.queue
    task = queue.begin_switch(precision)
    if task is not None:
        # Changing tabs or closing a CLI client must not interrupt replacement halfway.
        result = await asyncio.shield(task)
        if result["error"]:
            raise HTTPException(503, result["error"])
        return result
    return queue.model_status()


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
                 precision: Annotated[str | None, Form()] = None,
                 temperature: Annotated[float, Form(ge=0, le=2)] = 0,
                 top_p: Annotated[float, Form(gt=0, le=1)] = 1,
                 top_k: Annotated[int, Form(ge=-1)] = 0,
                 repetition_penalty: Annotated[float, Form(gt=0, allow_inf_nan=False)] = 1):
    queue = app.state.queue
    data, upload_name = payload
    job = queue.submit(data, dict(temperature=temperature, top_p=top_p, top_k=top_k,
                                  repetition_penalty=repetition_penalty), filename or upload_name, precision=precision)
    return JobStream(request, queue, job)


@app.post("/generate", dependencies=[Depends(local_request)])
async def generate(request: Request, precision: str | None = None):
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "Image exceeds 32 MB.")
        data.extend(chunk)
    queue = app.state.queue
    filename = request.query_params.get("filename") or unquote(request.headers.get("x-input-name", ""))
    job = queue.submit(data, {}, filename, precision=precision)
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
    if len(sys.argv) > 1:
        requested = sys.argv[1]
        if requested in VARIANTS:
            app.state.initial_precision = requested
        elif Path(requested).is_dir():
            # Compatibility with launchers that pass the verified BF16 directory.
            app.state.initial_precision, app.state.initial_path = "bf16", Path(requested)
        else:
            raise SystemExit(f"Unknown weight version or checkpoint: {requested}")
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("SVG_PORT", "7861")),
                timeout_graceful_shutdown=5)
