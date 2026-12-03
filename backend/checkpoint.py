"""Download and verify one pinned Unlimited-SVG checkpoint at a time."""
import argparse
import fcntl
import hashlib
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Variant:
    label: str
    repo: str
    revision: str
    mirror_repo: str | None
    mirror_revision: str | None
    sizes: dict[str, int]


VARIANTS = {
    "bf16": Variant(
        "BF16", "baidu/Unlimited-SVG", "b639846504cd82058351bd2db65da17c4a848b6c",
        "baidu/Unlimited-SVG", "7afd4592d56cfcf2a2a970afd4872567cfacf04f",
        {"LICENSE": 1060, "config.json": 2898, "tokenizer.json": 10350376,
         "model.safetensors.index.json": 257611, "model-00001-of-000001.safetensors": 6672547088},
    ),
    "q8": Variant(
        "Q8", "anionex/Unlimited-SVG-MLX-Q8", "2825b70df2c378b2cf2339568e9ed8731ccfa820",
        "Anionex/Unlimited-SVG-MLX-Q8", "8398af21c22525be9c9edaf8643720473d6bf45c",
        {"LICENSE": 1060, "config.json": 2900, "tokenizer.json": 10350376,
         "model.safetensors.index.json": 108503,
         "model-00001-of-00007.safetensors": 554599535, "model-00002-of-00007.safetensors": 589257852,
         "model-00003-of-00007.safetensors": 574811110, "model-00004-of-00007.safetensors": 574811151,
         "model-00005-of-00007.safetensors": 589257814, "model-00006-of-00007.safetensors": 598327666,
         "model-00007-of-00007.safetensors": 75652395},
    ),
    "q4": Variant(
        "Q4", "Xylolabs/Unlimited-SVG-MLX-4bit", "020c7dc41b7843b4e2b2a7c9ad3ac73e8aca1882",
        None, None,
        {"LICENSE": 1060, "NOTICE": 682, "config.json": 40648, "tokenizer.json": 10350376,
         "model.safetensors.index.json": 72461, "model.safetensors": 2710778485},
    ),
}

CACHE_ROOT = Path.home() / "Library/Caches/unlimited-svg-mac"
BLOCK = 32 * 1024 * 1024
CURL = ["/usr/bin/curl", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
        "--connect-timeout", "10", "--speed-limit", "1024", "--speed-time", "30"]


def checkpoint_path(precision):
    return CACHE_ROOT / VARIANTS[precision].revision


def is_installed(precision):
    """Check presence without reading gigabytes on every status request."""
    folder = checkpoint_path(precision)
    try:
        return all((folder / name).stat().st_size == size for name, size in VARIANTS[precision].sizes.items())
    except FileNotFoundError:
        return False


def sha256(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def _manifest(precision):
    lines = (Path(__file__).with_name("checksums") / f"{precision}.sha256").read_text().splitlines()
    return {name: expected for expected, name in (line.split() for line in lines)}


def _fingerprint(path, expected):
    stat = path.stat()
    return [expected, stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns]


def _save_verified(cache, fingerprints):
    temp = cache / ".verified.tmp"
    temp.write_text(json.dumps(fingerprints))
    temp.replace(cache / ".verified.json")


def _previously_verified(cache):
    try:
        record = json.loads((cache / ".verified.json").read_text())
    except (FileNotFoundError, ValueError):
        return {}
    return record if isinstance(record, dict) else {}


def _verified_file(path, expected, previous):
    try:
        stamp = _fingerprint(path, expected)
    except FileNotFoundError:
        return None
    return stamp if previous.get(path.name) == stamp or sha256(path) == expected else None


def verify_existing(precision):
    """Verify an installed checkpoint locally. Switching never downloads files."""
    cache = checkpoint_path(precision)
    if not is_installed(precision):
        raise ValueError(f"{precision.upper()} is not fully installed. Install it first.")
    with (cache / ".download.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        previous = _previously_verified(cache)
        current = {}
        for name, expected in _manifest(precision).items():
            path = cache / name
            current[name] = _verified_file(path, expected, previous)
            if current[name] is None:
                raise ValueError(f"{precision.upper()} failed SHA-256 verification for {name}. Reinstall it.")
        if current != previous:
            _save_verified(cache, current)
    return cache


def get_range(dest, parts, size, start, sources):
    end = min(size, start + BLOCK) - 1
    part = parts / str(start)
    if part.is_file() and part.stat().st_size == end - start + 1:
        return
    tmp = part.with_suffix(".tmp")
    for base, options in sources:
        result = subprocess.run(
            [*CURL, *options, "--retry", "1", "--range", f"{start}-{end}",
             "--max-filesize", str(end - start + 1), "--output", str(tmp),
             "--write-out", "%{http_code}", f"{base}/{dest.name}"], stdout=subprocess.PIPE)
        if result.returncode == 0 and result.stdout == b"206" and tmp.stat().st_size == end - start + 1:
            tmp.replace(part)
            return
    raise RuntimeError(f"Could not download {dest.name}, bytes {start}–{end}. Run again to resume.")


def fetch_weights(dest, expected, size, parts, sources):
    parts.mkdir(parents=True, exist_ok=True)
    starts = range(0, size, BLOCK)
    with ThreadPoolExecutor(max_workers=12) as pool:
        jobs = [pool.submit(get_range, dest, parts, size, start, sources) for start in starts]
        for done, job in enumerate(as_completed(jobs), 1):
            job.result()
            if done % 10 == 0 or done == len(starts):
                print(f"{dest.name}: {done}/{len(starts)} chunks", file=sys.stderr, flush=True)

    temp = dest.with_suffix(".joining")
    digest = hashlib.sha256()
    with temp.open("wb") as out:
        for start in starts:
            block = (parts / str(start)).read_bytes()
            digest.update(block)
            out.write(block)
    if digest.hexdigest() != expected:
        temp.unlink()
        for start in starts:
            (parts / str(start)).unlink()
        raise RuntimeError(f"SHA-256 mismatch for {dest.name}. Run again to retry.")
    temp.replace(dest)
    for start in starts:
        (parts / str(start)).unlink()


def ensure_checkpoint(precision="bf16"):
    variant = VARIANTS[precision]
    cache = checkpoint_path(precision)
    cache.mkdir(parents=True, exist_ok=True)
    manifest = _manifest(precision)
    sources = [(f"https://huggingface.co/{variant.repo}/resolve/{variant.revision}", [])]
    if variant.mirror_repo:
        sources.insert(0, (f"https://modelscope.cn/models/{variant.mirror_repo}/resolve/{variant.mirror_revision}",
                           ["--noproxy", "*"]))
    else:
        sources.append((f"https://hf-mirror.com/{variant.repo}/resolve/{variant.revision}", ["--noproxy", "*"]))
    with (cache / ".download.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        previous = _previously_verified(cache)
        current = {}
        for name, expected in manifest.items():
            dest = cache / name
            current[name] = _verified_file(dest, expected, previous)
            if current[name] is not None:
                continue
            if name.endswith(".safetensors"):
                # Retain the original BF16 chunk directory for interrupted installs.
                parts = cache / "chunks" if precision == "bf16" else cache / "chunks" / name
                fetch_weights(dest, expected, variant.sizes[name], parts, sources)
            else:
                tmp = dest.with_suffix(dest.suffix + ".part")
                for base, options in sources:
                    result = subprocess.run([*CURL, *options, "--retry", "2", "-o", str(tmp), f"{base}/{name}"])
                    if result.returncode == 0 and sha256(tmp) == expected:
                        os.replace(tmp, dest)
                        break
                else:
                    raise RuntimeError(f"Could not download or verify {name}. Run again to retry.")
            current[name] = _fingerprint(dest, expected)
        if current != previous:
            _save_verified(cache, current)
    return cache


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("precision", choices=VARIANTS, nargs="?", default="bf16")
    print(ensure_checkpoint(parser.parse_args().precision))
