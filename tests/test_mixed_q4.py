"""A miniature checkpoint exercises the packed experts and the full-precision vision path."""
import json
from pathlib import Path
import tempfile
import unittest

import mlx.core as mx
import mlx.nn as nn
from mlx.utils import tree_flatten
from mlx_vlm.models.switch_layers import SwitchLinear

from backend.mixed_q4 import load_mixed_weights


def small_model():
    model = nn.Module()
    model.language_model = nn.Module()
    model.language_model.lm_head = nn.Linear(64, 64, bias=False)
    model.mlp = nn.Module()
    model.mlp.switch_mlp = nn.Module()
    model.mlp.switch_mlp.up_proj = SwitchLinear(64, 64, 2, bias=False)
    model.vision = nn.Linear(8, 8, bias=False)
    return model


class MixedQ4Tests(unittest.TestCase):
    def setUp(self):
        self.enterContext(mx.stream(mx.cpu))
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.layout = {
            "language_model.lm_head": {"group_size": 64, "bits": 8, "mode": "affine"},
            "mlp.switch_mlp.up_proj": {"group_size": 64, "bits": 4, "mode": "affine"},
        }
        source = small_model()
        nn.quantize(source, class_predicate=lambda name, layer: self.layout.get(name, False))
        self.weights = dict(tree_flatten(source.parameters()))

    def save(self):
        shard = "model.safetensors"
        mx.save_safetensors(str(self.folder / shard), self.weights)
        (self.folder / "model.safetensors.index.json").write_text(json.dumps(
            {"weight_map": dict.fromkeys(self.weights, shard)}))

    def test_mixed_layers_load_at_their_declared_width(self):
        self.save()
        result = small_model()
        load_mixed_weights(result, self.folder, self.layout)
        self.assertEqual(result.language_model.lm_head.bits, 8)
        self.assertEqual(result.mlp.switch_mlp.up_proj.bits, 4)
        self.assertTrue(mx.array_equal(result.vision.weight, self.weights["vision.weight"]).item())

    def test_missing_vision_weights_cannot_fall_back_to_random(self):
        del self.weights["vision.weight"]
        self.save()
        with self.assertRaisesRegex(ValueError, "Missing"):
            load_mixed_weights(small_model(), self.folder, self.layout)

    def test_missing_expert_scales_cannot_fall_back_to_random(self):
        del self.weights["mlp.switch_mlp.up_proj.scales"]
        self.save()
        with self.assertRaisesRegex(ValueError, "affine tensors"):
            load_mixed_weights(small_model(), self.folder, self.layout)
