"""Exercise process replacement, request admission and rollback without loading MLX."""
import asyncio
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from fastapi import HTTPException

from backend.model_service import ModelService, model_slot
from backend.serve import ModelQueue


class WorkerSlotTests(unittest.TestCase):
    def test_benchmark_and_server_share_one_slot(self):
        with tempfile.TemporaryDirectory() as folder, patch("backend.model_service.CACHE", Path(folder)):
            probe = [
                sys.executable, "-c",
                "import sys\nfrom backend import model_service\n"
                "from pathlib import Path\n"
                "model_service.CACHE = Path(sys.argv[1])\n"
                "with model_service.model_slot(wait=False): pass",
                folder,
            ]
            with model_slot():
                busy = subprocess.run(probe, capture_output=True, text=True)
                self.assertNotEqual(busy.returncode, 0)
                self.assertIn("Another model is running", busy.stderr)
            subprocess.run(probe, check=True)


# This lightweight command implements the worker's wire protocol, including cancellation.
WORKER = """
import json, sys
def emit(value):
    print(json.dumps(value), flush=True)

assert sys.argv[1] == "model-worker"
if sys.argv[3].endswith("broken"):
    emit({"error": "invalid weights"})
    sys.exit(1)
emit({"ready": "test device"})
for line in sys.stdin.buffer:
    cmd = json.loads(line)
    data = sys.stdin.buffer.read(cmd["bytes"])
    emit({"stage": "prefill"})
    if data == b"hold":
        assert json.loads(sys.stdin.buffer.readline())["cancel"] == cmd["job"]
        emit({"error": "cancelled", "status": 410})
    else:
        emit({"svg": "<svg/>", "usage": {"completion_tokens": 2, "seconds": 1, "decode_tps": 1}})
"""


class SwitchingTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        (self.root / "backend").mkdir()
        (self.root / "backend" / "__init__.py").touch()
        (self.root / "backend" / "command.py").write_text(WORKER)
        self.enterContext(patch("backend.model_service.ROOT", self.root))
        self.enterContext(patch("backend.serve.is_installed", return_value=True))
        self.enterContext(patch("backend.serve.verify_existing", side_effect=lambda precision: self.root / precision))
        self.queue = ModelQueue(ModelService())
        self.addAsyncCleanup(self.queue.close)
        await self.queue.begin_switch("bf16")

    async def test_change_reaps_old_process_and_same_model_is_reused(self):
        first = self.queue.model.process
        self.assertIsNone(self.queue.begin_switch("bf16"))
        change = self.queue.begin_switch("q8")
        with self.assertRaises(HTTPException) as conflict:
            self.queue.submit(b"next", {})
        self.assertEqual(conflict.exception.status_code, 409)
        with self.assertRaises(HTTPException):
            self.queue.begin_switch("bf16")
        state = await change
        self.assertEqual(state["active"], "q8")
        self.assertIsNotNone(first.returncode)
        with self.assertRaises(ProcessLookupError):
            os.kill(first.pid, 0)
        with self.assertRaises(HTTPException):
            self.queue.submit(b"next", {}, precision="bf16")

    async def test_active_and_waiting_jobs_keep_their_model(self):
        job = self.queue.submit(b"hold", {})
        await asyncio.wait_for(job.events.get(), timeout=3)
        next_job = self.queue.submit(b"next", {})
        with self.assertRaises(HTTPException):
            self.queue.begin_switch("q8")
        self.assertEqual(self.queue.cancel(job), "cancelling")
        while True:
            event = await asyncio.wait_for(next_job.events.get(), timeout=3)
            if "finish" in event:
                self.assertEqual(event["finish"], "stop")
                break
        self.assertEqual(next_job.svg, "<svg/>")
        self.assertEqual(self.queue.model.precision, "bf16")

    async def test_failed_load_restores_previous_model(self):
        first = self.queue.model.process
        with patch("backend.serve.verify_existing", return_value=self.root / "broken"):
            status = await self.queue.begin_switch("q8")
        self.assertEqual(status["error"], "invalid weights")
        self.assertEqual(status["active"], "bf16")
        self.assertNotEqual(status["worker_pid"], first.pid)
        self.assertIsNotNone(first.returncode)

    async def wait_for_state(self, predicate):
        async with asyncio.timeout(5):
            while not predicate():
                await asyncio.sleep(0.01)

    async def test_idle_exit_recovers_same_weights_and_repeated_exit_stays_offline(self):
        first = self.queue.model.process
        first.kill()
        await self.wait_for_state(lambda: self.queue.model.ready and self.queue.model.process is not first)
        second = self.queue.model.process
        self.assertEqual(self.queue.model.precision, "bf16")
        self.assertIsNotNone(first.returncode)
        second.kill()
        await self.wait_for_state(lambda: self.queue.model_status()["error"] is not None)
        self.assertEqual(self.queue.model_status()["state"], "offline")
        with self.assertRaises(HTTPException):
            self.queue.submit(b"next", {})
        status = await self.queue.begin_switch("bf16")
        self.assertEqual(status["active"], "bf16")
        self.assertNotEqual(status["worker_pid"], second.pid)

    async def test_active_exit_fails_only_interrupted_job_and_preserves_fifo(self):
        active = self.queue.submit(b"hold", {})
        self.assertEqual((await active.events.get())["stage"], "prefill")
        queued = self.queue.submit(b"next", {})
        first = self.queue.model.process
        first.kill()
        event = await asyncio.wait_for(active.events.get(), 3)
        self.assertIn("interrupted", event["error"])
        self.assertEqual(active.error_status, 503)
        await self.wait_for_state(lambda: queued.svg == "<svg/>")
        self.assertIsNotNone(first.returncode)
        self.assertIsNot(self.queue.model.process, first)
        self.assertTrue(self.queue.can_restart)

    async def test_jobs_submitted_during_recovery_keep_order_and_can_cancel(self):
        loading, resume = asyncio.Event(), asyncio.Event()
        start = self.queue.model.start

        async def delayed_start(precision, checkpoint):
            loading.set()
            await resume.wait()
            await start(precision, checkpoint)

        with patch.object(self.queue.model, "start", delayed_start):
            self.queue.model.process.kill()
            await asyncio.wait_for(loading.wait(), 3)
            with self.assertRaises(HTTPException) as wrong_weights:
                self.queue.submit(b"bad", {}, precision="q8")
            self.assertEqual(wrong_weights.exception.status_code, 409)
            first = self.queue.submit(b"hold", {}, precision="bf16")
            removed = self.queue.submit(b"remove", {})
            last = self.queue.submit(b"next", {})
            self.assertEqual(self.queue.cancel(removed), "cancelled")
            self.assertEqual([job.id for job in self.queue.waiting], [first.id, last.id])
            resume.set()
            await self.wait_for_state(lambda: first.phase == "prefill")
            self.assertIs(self.queue.active, first)
            self.assertEqual(last.position, 1)
            self.queue.cancel(first)
            await self.wait_for_state(lambda: last.svg == "<svg/>" and self.queue.active is None)

    async def test_failed_recovery_finishes_queued_jobs_and_allows_manual_retry(self):
        active = self.queue.submit(b"hold", {})
        await active.events.get()
        queued = self.queue.submit(b"next", {})
        # The worker refuses any checkpoint whose path ends in 'broken'.
        self.queue.loaded_path = self.root / "broken"
        self.queue.model.process.kill()
        await self.wait_for_state(lambda: self.queue.model_status()["error"] == "invalid weights")
        await self.wait_for_state(lambda: not self.queue.waiting and self.queue.switch_task is None)
        self.assertEqual(queued.error_status, 503)
        self.assertFalse(self.queue.model.ready)
        self.assertEqual((await self.queue.begin_switch("q8"))["active"], "q8")

    async def test_missing_target_preserves_running_model(self):
        first = self.queue.model.process
        with patch("backend.serve.is_installed", return_value=False), self.assertRaises(HTTPException):
            self.queue.begin_switch("q8")
        self.assertIs(self.queue.model.process, first)
        self.assertEqual(self.queue.model.precision, "bf16")
