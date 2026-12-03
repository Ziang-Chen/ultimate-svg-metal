"""One Metal process, controlled through the CLI's private stdio protocol."""
import asyncio
from contextlib import contextmanager
import fcntl
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import queue
import sys
import threading
from xml.etree.ElementTree import ParseError

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path.home() / "Library/Caches/unlimited-svg-mac"
MAX_BYTES = 32 * 1024 * 1024


@contextmanager
def model_slot(*, wait=True):
    """One resident model across the workbench, CLI and benchmarks for this Mac user."""
    CACHE.mkdir(parents=True, exist_ok=True)
    with (CACHE / "worker.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("Another model is running. Stop it before starting a benchmark.") from exc
        yield


class JobError(Exception):
    def __init__(self, message, status=422):
        super().__init__(message)
        self.status = status


class WorkerUnavailable(RuntimeError):
    """The private worker channel closed or delivered an invalid record."""


def open_bitmap(data):
    image = Image.open(BytesIO(data))
    if image.width * image.height > 40_000_000:
        image.close()
        raise JobError("Image exceeds 40 megapixels.", 413)
    return image


class ModelService:
    """Called on one event loop. The caller serializes jobs and model changes."""

    def __init__(self):
        self.process = None
        self.precision = None
        self.device = None

    @property
    def ready(self):
        return self.process is not None and self.process.returncode is None and self.precision is not None

    async def start(self, precision, checkpoint):
        if self.process is not None:
            raise RuntimeError("Close the previous model worker before starting another.")
        self.process = await asyncio.create_subprocess_exec(
            sys.executable, "-m", "backend.command", "model-worker", precision, str(checkpoint), cwd=ROOT,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, limit=8 * 1024 * 1024,
        )
        try:
            ready = await asyncio.wait_for(self.receive(), timeout=300)
            if "ready" not in ready:
                raise RuntimeError(ready.get("error", "The model worker could not start."))
            self.precision = precision
            self.device = ready["ready"]
        except BaseException:
            await self.close()
            raise

    async def receive(self):
        line = await self.process.stdout.readline()
        if not line:
            raise WorkerUnavailable("The model worker exited.")
        item = json.loads(line)
        if not isinstance(item, dict):
            raise WorkerUnavailable("The model worker returned an invalid record.")
        return item

    def send(self, message):
        self.process.stdin.write(json.dumps(message, separators=(",", ":")).encode() + b"\n")

    async def generate(self, job_id, data, options, emit):
        if not self.ready:
            raise WorkerUnavailable("The model worker is offline.")
        try:
            self.send({"job": job_id, "bytes": len(data), "options": options})
            self.process.stdin.write(data)
            await self.process.stdin.drain()
            while True:
                item = await self.receive()
                if "svg" in item and "usage" in item:
                    return item["svg"], item["usage"]
                if "error" in item:
                    raise JobError(item["error"], item.get("status", 422))
                emit(item)
        except (OSError, ValueError) as exc:
            raise WorkerUnavailable("Lost communication with the model worker.") from exc

    def cancel(self, job_id):
        if self.ready:
            try:
                self.send({"cancel": job_id})
            except (BrokenPipeError, ConnectionResetError):
                pass

    async def close(self):
        process = self.process
        if process is None:
            return
        self.precision = self.device = None
        # Do not inherit a GPU allocation across a switch. Wait for actual process exit.
        if process.returncode is None:
            try:
                process.terminate()
            except ProcessLookupError:
                pass
        try:
            await asyncio.wait_for(process.wait(), timeout=5)
        except TimeoutError:
            try:
                process.kill()
            except ProcessLookupError:
                pass
            await process.wait()
        finally:
            process.stdin.close()
        self.process = None


def worker_main(precision, checkpoint):
    """The sole MLX owner. A control reader can cancel while Metal is decoding."""
    # Keep native/Python loader messages on stderr. Only JSON records go to the parent.
    output = os.fdopen(os.dup(sys.stdout.fileno()), "wb")
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    inbox = queue.SimpleQueue()

    def emit(item):
        output.write(json.dumps(item, ensure_ascii=False, separators=(",", ":")).encode() + b"\n")
        output.flush()

    def read_commands():
        current_id = cancel = None
        try:
            while line := sys.stdin.buffer.readline():
                cmd = json.loads(line)
                if "cancel" in cmd:
                    if current_id == cmd["cancel"]:
                        cancel.set()
                    continue
                size = cmd["bytes"]
                if not 0 <= size <= MAX_BYTES:
                    raise ValueError("Invalid image length.")
                data = sys.stdin.buffer.read(size)
                if len(data) != size:
                    break
                current_id, cancel = cmd["job"], threading.Event()
                inbox.put((data, cmd["options"], cancel))
                del data
        finally:
            # Also releases Metal if the supervisor is forcibly killed, even during load.
            os._exit(0)

    threading.Thread(target=read_commands, name="model-control", daemon=True).start()
    with model_slot():
        try:
            import mlx.core as mx
            from backend.inference import GenerationStopped, load_model, run_generation
            model = load_model(checkpoint, precision=precision)
            emit({"ready": mx.device_info()["device_name"]})
        except Exception as exc:
            logging.exception("Could not load %s weights", precision)
            emit({"error": f"Could not load {precision.upper()} weights: {exc}"})
            return 1

        while True:
            data, options, cancel = inbox.get()
            try:
                with open_bitmap(data) as image:
                    del data
                    svg, usage = run_generation(model, image, cancel=cancel, emit=emit, **options)
                emit({"svg": svg, "usage": usage})
            except GenerationStopped:
                emit({"error": "Generation cancelled.", "status": 410})
            except JobError as exc:
                emit({"error": str(exc), "status": exc.status})
            except (OSError, ValueError, ParseError, Image.DecompressionBombError) as exc:
                emit({"error": str(exc), "status": 422})
            except Exception:
                logging.exception("Model generation failed")
                emit({"error": "Local inference failed. See the server log.", "status": 500})
