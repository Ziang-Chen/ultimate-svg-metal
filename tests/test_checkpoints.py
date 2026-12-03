import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend import checkpoint


class CheckpointCatalog(unittest.TestCase):
    def test_every_pinned_file_has_a_size_and_digest(self):
        for key, variant in checkpoint.VARIANTS.items():
            with self.subTest(precision=key):
                manifest = checkpoint._manifest(key)
                self.assertEqual(variant.sizes.keys(), manifest.keys())
                for name, digest in manifest.items():
                    self.assertGreater(variant.sizes[name], 0)
                    self.assertRegex(digest, r"^[a-f0-9]{64}$")


class Checkpoints(unittest.TestCase):
    def setUp(self):
        cache = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(checkpoint, "CACHE_ROOT", cache))
        name = "model.safetensors"
        self.payload = b"sample checkpoint"
        self.filename = name
        variants = {
            key: checkpoint.Variant(key.upper(), "upstream", key, "mirror", key, {name: len(self.payload)})
            for key in ("bf16", "q8")
        }
        self.enterContext(patch.object(checkpoint, "VARIANTS", variants))
        digest = hashlib.sha256(self.payload).hexdigest()
        self.enterContext(patch.object(checkpoint, "_manifest", return_value={name: digest}))
        self.fetch = self.enterContext(patch.object(checkpoint, "fetch_weights", side_effect=self.write_weights))

    def write_weights(self, dest, expected, size, parts, sources):
        dest.write_bytes(self.payload)

    def test_install_only_selected_weights_and_reuse_verified_files(self):
        cache = checkpoint.ensure_checkpoint("q8")
        self.fetch.assert_called_once()
        self.assertTrue(checkpoint.is_installed("q8"))
        self.assertFalse(checkpoint.checkpoint_path("bf16").exists())
        with patch.object(checkpoint, "sha256", side_effect=AssertionError("unchanged file rehashed")):
            self.assertEqual(checkpoint.ensure_checkpoint("q8"), cache)
            self.assertEqual(checkpoint.verify_existing("q8"), cache)
        self.fetch.assert_called_once()
        with self.assertRaisesRegex(ValueError, "not fully installed"):
            checkpoint.verify_existing("bf16")
        self.assertFalse(checkpoint.checkpoint_path("bf16").exists())

    def test_detect_and_repair_same_size_corruption(self):
        cache = checkpoint.ensure_checkpoint("q8")
        dest = cache / self.filename
        dest.write_bytes(b"x" * len(self.payload))
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            checkpoint.verify_existing("q8")
        self.fetch.assert_called_once()
        checkpoint.ensure_checkpoint("q8")
        self.assertEqual(self.fetch.call_count, 2)
        self.assertEqual(dest.read_bytes(), self.payload)
        self.assertEqual(checkpoint.verify_existing("q8"), cache)
