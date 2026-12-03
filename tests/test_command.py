import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend import command


class CommandTests(unittest.TestCase):
    def test_install_selects_only_requested_weights_and_remembers_order(self):
        with tempfile.TemporaryDirectory() as root:
            cache = Path(root)
            with patch.object(command, "CACHE", cache), patch.object(command, "PREFERENCE", cache / "preferred"), \
                    patch.object(command, "ensure_checkpoint", return_value=cache) as ensure:
                command.install(["q8", "bf16", "q8"])
                self.assertEqual([call.args for call in ensure.call_args_list], [("q8",), ("bf16",)])
                self.assertEqual((cache / "preferred").read_text().strip(), "q8")

    def test_explicit_version_is_checked_by_generation_even_after_switch(self):
        with patch.object(command, "switch") as switch, \
                patch.object(command, "request") as request, \
                tempfile.TemporaryDirectory() as root:
            image = Path(root) / "test image.png"
            image.write_bytes(b"input")
            result = io.BytesIO(b"<svg/>")
            result.headers = {}
            request.return_value = result
            self.assertEqual(command.remote_convert(image, "q8", {"precision": "bf16"}), b"<svg/>")
            switch.assert_called_once_with("q8")
            request.assert_called_once_with("/generate?filename=test+image.png&precision=q8", data=b"input")

    def test_launch_and_convert_wake_an_existing_offline_service(self):
        state = {"state": "offline", "precision": None}
        with patch.object(command, "health", return_value=state), \
                patch.object(command, "installed", return_value=["q8"]), \
                patch.object(command, "preferred", return_value="q8"), \
                patch.object(command, "switch") as switch:
            command.serve(None)
            switch.assert_called_once_with("q8")
            switch.reset_mock()
            with tempfile.TemporaryDirectory() as root, patch.object(command, "request") as request:
                image = Path(root) / "sample.png"
                image.write_bytes(b"input")
                response = io.BytesIO(b"<svg/>")
                response.headers = {}
                request.return_value = response
                self.assertEqual(command.remote_convert(image, None, state), b"<svg/>")
                switch.assert_called_once_with("q8")

    def test_legacy_input_and_duplicate_default_outputs_preserve_files(self):
        with tempfile.TemporaryDirectory() as root, patch.object(command, "convert", return_value=b"<svg/>"):
            image = Path(root) / "input.png"
            image.write_bytes(b"input")
            output = Path(root) / "input-vector.svg"
            output.write_text("existing")
            command.main([str(image)])
            self.assertEqual(output.read_text(), "existing")
            self.assertEqual((Path(root) / "input-vector-2.svg").read_bytes(), b"<svg/>")
            with self.assertRaisesRegex(ValueError, "already exists"):
                command.main(["convert", str(image), str(output)])
