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

from model_service import ModelService, model_slot
from serve import ModelQueue


class WorkerSlotTests(unittest.TestCase):
    def test_benchmark_and_server_share_one_slot(self):
        with tempfile.TemporaryDirectory() as folder, patch("model_service.CACHE", Path(folder)):
            probe = [
                sys.executable, "-c",
                "import model_service, sys\n"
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
        (self.root / "command.py").write_text(WORKER)
        self.enterContext(patch("model_service.ROOT", self.root))
        self.enterContext(patch("serve.is_installed", return_value=True))
        self.enterContext(patch("serve.verify_existing", side_effect=lambda precision: self.root / precision))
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
        with patch("serve.verify_existing", return_value=self.root / "broken"):
            status = await self.queue.begin_switch("q8")
        self.assertEqual(status["error"], "invalid weights")
        self.assertEqual(status["active"], "bf16")
        self.assertNotEqual(status["worker_pid"], first.pid)
        self.assertIsNotNone(first.returncode)

    async def test_missing_target_preserves_running_model(self):
        first = self.queue.model.process
        with patch("serve.is_installed", return_value=False), self.assertRaises(HTTPException):
            self.queue.begin_switch("q8")
        self.assertIs(self.queue.model.process, first)
        self.assertEqual(self.queue.model.precision, "bf16")
