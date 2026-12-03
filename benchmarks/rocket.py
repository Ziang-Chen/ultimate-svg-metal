"""Measure complete rocket conversions and optionally replay Q8 decode stages on Metal.

Run with the project's Python, e.g. .venv/bin/python benchmarks/rocket.py q8 --profile.
Each stdout line is a JSON record. Stage timings include the cost of evaluating and
waiting at each named boundary. Compare them to the synchronized whole-step controls.
"""
import argparse
from collections import defaultdict
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
from statistics import mean, median
import sys
from tempfile import TemporaryDirectory
from threading import Event
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image

from backend.checkpoint import verify_existing
from backend.model_service import model_slot


def emit(**record):
    print(json.dumps(record), flush=True)


def complete_runs(model, image_path, expected, runs, **labels):
    import mlx.core as mx
    from backend.inference import run_generation

    matched = True
    with TemporaryDirectory() as archive:
        model.archive_dir = Path(archive)
        for index in range(1, runs + 1):
            model.cached_key = None
            model.cached_embeds = None
            mx.clear_cache()
            with Image.open(image_path) as image:
                svg, metrics = run_generation(model, image, cancel=Event(), emit=lambda event: None)
            digest = sha256(svg.encode()).hexdigest()
            matched = matched and digest == expected
            emit(kind="complete", run=index, svg_sha256=digest,
                 matches_reference=digest == expected, **labels, **metrics)
    return matched


def timed_stage(name, times, function):
    import mlx.core as mx

    start = perf_counter()
    result = function()
    if isinstance(result, tuple):
        mx.eval(*result)
    else:
        mx.eval(result)
    times[name] += (perf_counter() - start) * 1000
    return result


def split_moe(module, hidden, residual, times):
    import mlx.core as mx

    def route():
        scores = mx.softmax(hidden.astype(mx.float32) @ module.gate.weight.T, axis=-1, precise=True)
        count = module.num_experts_per_tok
        indices = mx.argpartition(-scores, kth=count - 1, axis=-1)[..., :count]
        return indices, mx.take_along_axis(scores, indices, axis=-1)

    indices, weights = timed_stage("router", times, route)

    def experts():
        routed = module.switch_mlp(hidden, indices) * weights[..., None]
        return routed.sum(axis=-2).astype(hidden.dtype)

    routed = timed_stage("routed_experts", times, experts)
    return timed_stage("shared_experts_and_residual", times, lambda: residual + (routed + module.shared_experts(hidden)))


def step(model, token, cache, mode, times):
    import mlx.core as mx
    from mlx_vlm.models.base import create_attention_mask

    lm = model.model.language_model

    def body():
        return lm.model(token[:, None], cache=cache)[:, -1]

    if mode == "body_head":
        hidden = timed_stage("body", times, body)
        return timed_stage("head", times, lambda: model.greedy_head(hidden))
    if mode in ("layers", "moe"):
        hidden = lm.model.embed_tokens(token[:, None])
        mask = create_attention_mask(hidden, cache[0])
        for layer, layer_cache in zip(lm.model.layers, cache):
            def attention():
                return hidden + layer.self_attn(layer.input_layernorm(hidden), mask, layer_cache)

            hidden = timed_stage("attention", times, attention)
            if mode == "moe" and hasattr(layer.mlp, "switch_mlp"):
                hidden = split_moe(layer.mlp, layer.post_attention_layernorm(hidden), hidden, times)
            else:
                hidden = timed_stage("feed_forward", times,
                                     lambda: hidden + layer.mlp(layer.post_attention_layernorm(hidden)))
        hidden = lm.model.norm(hidden)[:, -1]
        result = model.greedy_head(hidden)
    else:
        hidden = body()
        result = mx.argmax(lm.lm_head(hidden), axis=-1) if mode == "full_head" else model.greedy_head(hidden)
    mx.eval(result)
    return result


def replay(model, image_path):
    import mlx.core as mx
    from mlx_vlm.models.cache import KVCache
    from unlimited_svg_mlx.model import load_canvas

    cache = [KVCache() for _ in model.model.layers]
    for layer_cache in cache:
        layer_cache.step = 1024
    with Image.open(image_path) as image:
        embeddings = model._embed(load_canvas(image))
    lm = model.model.language_model
    hidden = lm.model(model.input_ids, inputs_embeds=embeddings, cache=cache)[:, -1]
    token = model.greedy_head(hidden)
    mx.eval(token)
    generated = 0
    for prefix in (256, 1536):
        while generated < prefix:
            token = step(model, token, cache, "whole", {})
            generated += 1
        # Replay overwrites the cache tail. All modes start at the same prefix and token.
        offset = cache[0].offset
        reference = None
        for mode in ("whole", "body_head", "full_head", "layers", "moe", "whole_again"):
            for layer_cache in cache:
                layer_cache.offset = offset
            current = token
            ids = []
            samples = defaultdict(list)
            for index in range(68):
                times = defaultdict(float)
                start = perf_counter()
                current = step(model, current, cache, mode, times)
                times["step"] = (perf_counter() - start) * 1000
                ids.append(current.item())
                if index >= 4:
                    for stage, elapsed in times.items():
                        samples[stage].append(elapsed)
            if reference is None:
                reference = ids
            emit(kind="replay", mode=mode, generated_prefix=prefix, kv_length=offset, measured_steps=64,
                 same_tokens=ids == reference, mean_ms={key: mean(items) for key, items in samples.items()},
                 median_ms={key: median(items) for key, items in samples.items()})
        for layer_cache in cache:
            layer_cache.offset = offset


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("precision", choices=["bf16", "q8"])
    parser.add_argument("--runs", type=int, default=3, help="complete resident-model conversions (default: 3)")
    parser.add_argument("--profile", action="store_true", help="also replay the original screened Q8 decoder")
    args = parser.parse_args()
    if args.runs < 0 or (args.runs == 0 and not args.profile):
        parser.error("Choose at least one complete run or a profile.")
    if args.profile and args.precision != "q8":
        parser.error("The stage replay is for Q8.")
    try:
        with model_slot(wait=False):
            benchmark(args)
    except RuntimeError as exc:
        parser.exit(1, f"{exc}\n")


def benchmark(args):
    import mlx.core as mx
    from backend.inference import load_model

    model = load_model(verify_existing(args.precision), args.precision)
    if args.profile and model.greedy_head is None:
        raise RuntimeError("The stage replay requires SVG_SCREENED_HEAD=1.")
    image_path = ROOT / "examples/toy-rocket.png"
    reference_path = ROOT / "examples/toy-rocket.svg"
    if args.precision == "q8":
        reference_path = ROOT / "examples/variants/toy-rocket-q8.svg"
    expected = sha256(reference_path.read_bytes()).hexdigest()
    emit(kind="environment", precision=args.precision, mlx=version("mlx"), device=mx.device_info()["device_name"],
         input_sha256=sha256(image_path.read_bytes()).hexdigest(), reference_sha256=expected,
         screened_head=model.greedy_head is not None)
    complete_runs(model, image_path, expected, args.runs)
    if args.profile:
        replay(model, image_path)


if __name__ == "__main__":
    main()
