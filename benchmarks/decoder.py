"""Compare a batch-one Q8 decoder experiment against stock on the same rocket."""
import argparse
from contextlib import contextmanager, nullcontext
from functools import cache
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import mlx.core as mx
from mlx_vlm.models.switch_layers import SwitchGLU

from q8_decoder import greedy_tokens
from rocket import ROOT, complete_runs, emit, model_slot, verify_existing


@cache
def fused_projection():
    return mx.fast.metal_kernel(
        name="svg_bench_q8_experts",
        input_names=["x", "indices", "gate_w", "gate_s", "gate_b", "up_w", "up_s", "up_b"],
        output_names=["out"],
        source=Path(__file__).with_name("q8_experts.metal").read_text(),
    )


class FusedExperts(SwitchGLU):
    def __call__(self, x, indices):
        if x.shape != (1, 1, 1280) or x.dtype != mx.bfloat16 or indices.shape != (1, 1, 6):
            return super().__call__(x, indices)
        gate, up = self.gate_proj, self.up_proj
        width = gate.output_dims
        projected, = fused_projection()(
            inputs=[x, indices, gate.weight, gate.scales, gate.biases, up.weight, up.scales, up.biases],
            template=[("K", x.shape[-1]), ("N", width), ("ROWS", 4), ("LANE_K", 8)],
            grid=(width // 4 * 32, indices.size, 1), threadgroup=(128, 1, 1),
            output_shapes=[(*indices.shape, 1, width)], output_dtypes=[x.dtype],
        )
        return self.down_proj(projected, indices, sorted_indices=False).squeeze(-2)


@contextmanager
def paired_experts(model):
    switches = [layer.mlp.switch_mlp for layer in model.model.layers if hasattr(layer.mlp, "switch_mlp")]
    if not switches or any(
        type(switch) is not SwitchGLU or proj.bits != 8 or proj.group_size != 64 or proj.mode != "affine"
        or proj.weight.shape != (64, 896, 320) or proj.weight.dtype != mx.uint32
        or proj.scales.dtype != mx.bfloat16 or proj.biases.dtype != mx.bfloat16 or "bias" in proj
        for switch in switches for proj in (switch.gate_proj, switch.up_proj)
    ):
        raise ValueError("The fused experiment requires the pinned batch-one affine Q8 expert layout.")
    try:
        for switch in switches:
            switch.__class__ = FusedExperts
        yield
    finally:
        for switch in switches:
            switch.__class__ = SwitchGLU


def compare(candidate, pairs):
    from backend.inference import load_model

    image = ROOT / "examples/toy-rocket.png"
    expected = sha256((ROOT / "examples/variants/toy-rocket-q8.svg").read_bytes()).hexdigest()
    model = load_model(verify_existing("q8"), "q8")
    if model.greedy_head is None:
        raise ValueError("Use the screened greedy head for this comparison.")
    emit(kind="comparison", candidate=candidate, device=mx.device_info()["device_name"],
         input_sha256=sha256(image.read_bytes()).hexdigest(), reference_sha256=expected)
    def sequence_tokens(canvas, temperature, max_tokens, seed):
        if temperature != 0 or seed is not None:
            raise ValueError("The sequence KV experiment requires unseeded greedy decoding.")
        return greedy_tokens(model, canvas, max_tokens)

    for pair in range(1, pairs + 1):
        order = ("stock", candidate) if pair % 2 else (candidate, "stock")
        for variant in order:
            context = nullcontext()
            if variant == "sequence-kv":
                context = patch.object(model, "_tokens", sequence_tokens)
            elif variant == "fused-experts":
                context = paired_experts(model)
            with context:
                if not complete_runs(model, image, expected, 1, pair=pair, variant=variant):
                    raise RuntimeError(f"{variant} produced a different SVG in pair {pair}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", choices=("sequence-kv", "fused-experts"))
    parser.add_argument("--pairs", type=int, default=3)
    args = parser.parse_args()
    if args.pairs < 1:
        parser.error("--pairs must be positive")
    with model_slot(wait=False):
        compare(args.candidate, args.pairs)
