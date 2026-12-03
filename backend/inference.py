"""Single-image generation with upstream MLX decoding and measured token events.

The custom sampling loop adapts the MIT-licensed unlimited-svg-mlx single-image
decoder. Its copyright and permission notice is in licenses/unlimited-svg-mlx.txt.
"""

from contextvars import ContextVar
import json
import math
import os
from pathlib import Path
import re
import time
from xml.etree.ElementTree import ParseError, fromstring
from xml.parsers import expat

import mlx.core as mx
from mlx_vlm.models.cache import KVCache
from mlx_vlm.models.deepseekocr import Model, ModelConfig
from mlx_vlm.models.deepseekocr.language import DeepseekV2MoE
from mlx_vlm.sample_utils import make_sampler
from tokenizers import Tokenizer
from tokenizers.decoders import DecodeStream
from unlimited_svg_mlx import UnlimitedSVG
from unlimited_svg_mlx.archive import GenerationArchive, default_archive_dir
from unlimited_svg_mlx.head import GreedyHead
from unlimited_svg_mlx.model import GlobalAttention, OfficialMoE, load_canvas, sam

from backend.mixed_q4 import load_mixed_weights


class GenerationStopped(Exception):
    """The request owner stopped generation."""


_vision_cancel = ContextVar("vision_cancel", default=None)


def _check_vision_cancel():
    event = _vision_cancel.get()
    if event is not None and event.is_set():
        raise GenerationStopped()


class CancellableAttention(GlobalAttention):
    """Pinned upstream attention with cancellation polling at its existing tile barriers."""

    def __call__(self, x):
        _check_vision_cancel()
        batch, height, width, channels = x.shape
        length = height * width
        heads = self.num_heads
        q, k, v = (
            self.qkv(x).reshape(batch, length, 3, heads, -1).transpose(2, 0, 3, 1, 4)
        )
        rh, rw = sam.add_decomposed_rel_pos(
            q.reshape(batch * heads, length, -1),
            self.rel_pos_h,
            self.rel_pos_w,
            (height, width),
            (height, width),
        )
        outputs = []
        for start in range(0, length, 1024):
            end = min(length, start + 1024)
            bias = (rh[:, start:end] + rw[:, start:end]).reshape(
                batch, heads, end - start, length
            )
            out = mx.fast.scaled_dot_product_attention(
                q[:, :, start:end], k, v, scale=self.scale, mask=bias
            )
            mx.eval(out)
            _check_vision_cancel()
            outputs.append(out)
        return self.proj(
            mx.concatenate(outputs, axis=2).transpose(0, 2, 1, 3).reshape(x.shape)
        )


class ProfiledSVG(UnlimitedSVG):
    def _embed(self, canvas):
        _check_vision_cancel()
        previous = self.cached_embeds
        start = time.perf_counter()
        embeddings = super()._embed(canvas)
        _check_vision_cancel()
        self.vision_seconds = time.perf_counter() - start
        self.vision_cached = embeddings is previous
        return embeddings


class MixedQ4SVG(ProfiledSVG):
    """Use the pinned decoder and preprocessing with the mixed Q4 tensor layout."""

    def __init__(self, folder, screened_head):
        if not mx.metal.is_available():
            raise RuntimeError("Unlimited-SVG requires an Apple Silicon Mac with Metal.")
        folder = Path(folder)
        settings = json.loads((folder / "config.json").read_text())
        config = ModelConfig.from_dict(settings)
        config.vision_config.layer_norm_eps = 1e-5
        self.model = Model(config)
        load_mixed_weights(self.model, folder, settings["quantization"])
        self.model.eval()
        self.greedy_head = GreedyHead(self.model.language_model.lm_head, quantized=True) if screened_head else None
        for block in self.model.sam_model.blocks:
            if block.window_size == 0:
                block.attn.__class__ = CancellableAttention
        for layer in self.model.layers:
            if isinstance(layer.mlp, DeepseekV2MoE):
                layer.mlp.__class__ = OfficialMoE
                layer.mlp.gate.weight = layer.mlp.gate.weight.astype(mx.float32)
        mx.eval(self.model.parameters())

        self.tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        image_id = self.tokenizer.token_to_id("<image>")
        self.eos = self.tokenizer.token_to_id("<｜end▁of▁sentence｜>")
        if image_id != 128815 or self.eos != 1:
            raise ValueError("Unexpected special tokens in the Q4 checkpoint.")
        suffix = self.tokenizer.encode(" SVG:", add_special_tokens=False).ids
        self.ids = [0] + [image_id] * (32 * 33 + 1) + suffix
        self.input_ids = mx.array([self.ids])
        self.archive_dir = default_archive_dir()
        self.last_saved_path = self.cached_key = self.cached_embeds = None
        mx.clear_cache()


def load_model(checkpoint, precision="bf16"):
    screened_head = os.environ.get("SVG_SCREENED_HEAD", "1") == "1"
    if precision == "q4":
        return MixedQ4SVG(checkpoint, screened_head)
    model = ProfiledSVG(precision=precision, model_dir=checkpoint, screened_head=screened_head)
    for block in model.model.sam_model.blocks:
        if isinstance(block.attn, GlobalAttention):
            block.attn.__class__ = CancellableAttention
    return model


def _sample_tokens(model, canvas, temperature, top_p, top_k, penalty):
    """Single-image autoregressive sampling with request-local KV and token history."""
    lm = model.model.language_model
    sampler = make_sampler(temp=temperature, top_p=top_p, top_k=max(0, top_k))
    caches = [KVCache() for _ in model.model.layers]
    for cache in caches:
        cache.step = 1024
    embeddings = model._embed(canvas)
    hidden = lm.model(model.input_ids, inputs_embeds=embeddings, cache=caches)
    seen = None
    if penalty != 1:
        seen = mx.zeros((lm.lm_head.weight.shape[0],), dtype=mx.bool_)
        seen[mx.array(sorted(set(model.ids)))] = True

    def choose(hidden, seen):
        logits = lm.lm_head(hidden[:, -1]).astype(mx.float32)
        if seen is not None:
            adjusted = mx.where(logits < 0, logits * penalty, logits / penalty)
            logits = mx.where(seen, adjusted, logits)
        if temperature == 0:
            return mx.argmax(logits, axis=-1)
        return sampler(logits - mx.logsumexp(logits, axis=-1, keepdims=True))

    token = choose(hidden, seen)
    while True:
        if seen is not None:
            seen[token] = True
        following = choose(lm.model(token[:, None], cache=caches), seen)
        mx.async_eval(following)
        yield token.item()
        token = following


_ATTRIBUTE = re.compile(rb"""\s+([^\s=/>]+)\s*=\s*("[^"]*"|'[^']*')""")
_DUPLICATE = expat.errors.codes[expat.errors.XML_ERROR_DUPLICATE_ATTRIBUTE]


def repair_duplicate_attributes(raw):
    """Remove only a repeated literal attribute name identified by Expat. First value wins."""
    match = re.search(r"<svg\b.*?</svg>", raw, re.DOTALL)
    if match is None:
        raise ValueError("Missing a complete closing SVG tag.")
    data = match.group().encode("utf-8")
    removed = 0
    conflicting = 0
    while True:
        parser = expat.ParserCreate(namespace_separator="}")
        try:
            parser.Parse(data, True)
            break
        except expat.ExpatError as error:
            if error.code != _DUPLICATE:
                raise ValueError(str(error)) from error
            pos = parser.ErrorByteIndex
            start = data.rfind(b"<", 0, pos)
            tag = re.match(rb"<[^\s/>]+", data[start:]) if start >= 0 else None
            if tag is None:
                raise ValueError(str(error)) from error
            cursor = start + tag.end()
            seen = {}
            while attr := _ATTRIBUTE.match(data, cursor):
                name, value = attr.groups()
                if attr.start(1) == pos and name in seen:
                    conflicting += int(seen[name] != value[1:-1])
                    data = data[:attr.start()] + data[attr.end():]
                    removed += 1
                    break
                if attr.start(1) >= pos:
                    raise ValueError(str(error)) from error
                seen.setdefault(name, value[1:-1])
                cursor = attr.end()
            else:
                raise ValueError(str(error)) from error
    if fromstring(data).tag not in ("svg", "{http://www.w3.org/2000/svg}svg"):
        raise ValueError("Expected an SVG root element.")
    return data.decode("utf-8"), removed, conflicting


def run_generation(model, image, *, temperature=0.0, top_p=1.0, top_k=0,
                   repetition_penalty=1.0, cancel, emit, max_tokens=30000):
    """Emit records to the owning request; return complete SVG and server-side timings."""
    model._validate(temperature, max_tokens)
    if not 0 < top_p <= 1:
        raise ValueError("Top-p must be greater than 0 and at most 1.")
    if not isinstance(top_k, int) or not -1 <= top_k <= model.tokenizer.get_vocab_size():
        raise ValueError("Top-k must be an integer from -1 through the vocabulary size.")
    if not math.isfinite(repetition_penalty) or repetition_penalty <= 0:
        raise ValueError("Repetition penalty must be finite and greater than 0.")
    if cancel.is_set():
        raise GenerationStopped()

    started = time.perf_counter()
    emit({"stage": "prefill", "prompt_tokens": len(model.ids), "max_tokens": max_tokens})
    canvas = load_canvas(image)
    if repetition_penalty == 1 and (temperature == 0 or (top_p == 1 and top_k <= 0)):
        source = model._tokens(canvas, temperature, max_tokens, None)
    else:
        source = _sample_tokens(model, canvas, temperature, top_p, top_k, repetition_penalty)

    first = last = sent = None
    ids = []
    pending = []
    stream = DecodeStream(skip_special_tokens=False)
    archive = GenerationArchive(model.archive_dir)
    model.last_saved_path = None

    def rate():
        return (len(ids) - 1) / (last - first) if len(ids) > 1 and last > first else 0.0

    def flush():
        if pending:
            emit({"text": "".join(pending), "completion_tokens": len(ids), "decode_tps": rate()})
            pending.clear()

    context_token = _vision_cancel.set(cancel)
    try:
        _check_vision_cancel()
        for token in source:
            if cancel.is_set():
                raise GenerationStopped()
            if token == model.eos:
                break
            last = time.perf_counter()
            if first is None:
                first = last
            ids.append(token)
            fragment = stream.step(model.tokenizer, token)
            if fragment:
                pending.append(fragment)
            if sent is None or last - sent >= 0.08:
                flush()
                sent = last
            if len(ids) >= max_tokens:
                break
        flush()
        removed = conflicting = 0
        try:
            svg = model._result(ids)
        except ParseError as exc:
            if exc.code != _DUPLICATE:
                raise
            raw = model.tokenizer.decode(ids, skip_special_tokens=False)
            svg, removed, conflicting = repair_duplicate_attributes(raw)
            archive.write(".raw.txt", raw)
    except (GenerationStopped, KeyboardInterrupt, ValueError, ParseError):
        flush()
        if ids:
            model.last_saved_path = archive.partial(model.tokenizer.decode(ids, skip_special_tokens=False))
        raise
    finally:
        _vision_cancel.reset(context_token)
        source.close()

    model.last_saved_path = archive.write(".svg", svg)
    elapsed = time.perf_counter() - started
    return svg, {"repaired": bool(removed), "removed_duplicate_attributes": removed,
                 "conflicting_duplicate_attributes": conflicting, "vision_seconds": model.vision_seconds, "vision_cached": model.vision_cached,
                 "completion_tokens": len(ids), "decode_tps": rate(),
                 "generation_tps": len(ids) / elapsed, "seconds": elapsed,
                 "first_token_seconds": first - started if first is not None else 0}
