"""Read Xylolabs' prepacked mixed 4/8-bit MLX weights."""
import json

import mlx.core as mx
import mlx.nn as nn


def load_mixed_weights(model, folder, quantization):
    shard = "model.safetensors"
    index = json.loads((folder / "model.safetensors.index.json").read_text())["weight_map"]
    if set(index.values()) != {shard}:
        raise ValueError("Expected a single mixed Q4 model.safetensors shard.")
    weights = mx.load(str(folder / shard))
    if weights.keys() != index.keys():
        raise ValueError("Q4 checkpoint tensors do not match the shard index.")

    # Use packed layers exactly where the checkpoint supplies scale and bias tensors.
    # Applying the default 4-bit setting globally would misread the 8-bit output head.
    layout = {key: value for key, value in quantization.items() if isinstance(value, dict)}
    scales = {key.removesuffix(".scales") for key in weights if key.endswith(".scales")}
    biases = {key.removesuffix(".biases") for key in weights if key.endswith(".biases")}
    if layout.keys() != scales or scales != biases:
        raise ValueError("Q4 layer settings do not match the checkpoint's affine tensors.")
    for name, settings in layout.items():
        bits = 4 if ".switch_mlp." in name else 8
        if settings != {"bits": bits, "group_size": 64, "mode": "affine"}:
            raise ValueError(f"Unexpected mixed Q4 settings for {name}.")
    if layout.get("language_model.lm_head", {}).get("bits") != 8:
        raise ValueError("The mixed Q4 decoder requires an 8-bit output head.")

    nn.quantize(model, class_predicate=lambda path, layer: layout.get(path, False))
    # strict=True checks the entire architecture, including every router, expert and
    # vision block, as well as packed tensor shapes. No random parameters survive.
    model.load_weights(list(weights.items()), strict=True)
