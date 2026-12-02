"""Fetch Baidu's pinned BF16 checkpoint and print its verified local directory."""
import fcntl
import hashlib
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HF_REV = "b639846504cd82058351bd2db65da17c4a848b6c"
MS_REV = "7afd4592d56cfcf2a2a970afd4872567cfacf04f"
CACHE = Path.home() / "Library/Caches/unlimited-svg-mac" / HF_REV
MANIFEST = Path(__file__).with_name("bf16.sha256")
WEIGHT_BYTES = 6_672_547_088
BLOCK = 32 * 1024 * 1024
SOURCES = [
    (f"https://modelscope.cn/models/baidu/Unlimited-SVG/resolve/{MS_REV}", ["--noproxy", "*"]),
    (f"https://huggingface.co/baidu/Unlimited-SVG/resolve/{HF_REV}", []),
]
CURL = ["/usr/bin/curl", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
        "--connect-timeout", "10", "--speed-limit", "1024", "--speed-time", "30"]


def sha256(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def get_range(dest, parts, size, start):
    end = min(size, start + BLOCK) - 1
    part = parts / str(start)
    if part.is_file() and part.stat().st_size == end - start + 1:
        return
    tmp = part.with_suffix(".tmp")
    for base, options in SOURCES:
        result = subprocess.run(
            [*CURL, *options, "--retry", "1", "--range", f"{start}-{end}",
             "--max-filesize", str(end - start + 1), "--output", str(tmp),
             "--write-out", "%{http_code}", f"{base}/{dest.name}"], stdout=subprocess.PIPE)
        if result.returncode == 0 and result.stdout == b"206" and tmp.stat().st_size == end - start + 1:
            tmp.replace(part)
            return
    raise RuntimeError(f"Could not download bytes {start}–{end}. Run again to resume.")


def fetch_weights(dest, expected):
    parts = CACHE / "chunks"
    parts.mkdir(exist_ok=True)
    starts = range(0, WEIGHT_BYTES, BLOCK)
    with ThreadPoolExecutor(max_workers=12) as pool:
        jobs = [pool.submit(get_range, dest, parts, WEIGHT_BYTES, start) for start in starts]
        for done, job in enumerate(as_completed(jobs), 1):
            job.result()
            if done % 10 == 0 or done == len(starts):
                print(f"Downloading checkpoint chunks {done}/{len(starts)}", file=sys.stderr, flush=True)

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
        raise RuntimeError("Checkpoint SHA-256 mismatch. Run again to retry.")
    temp.replace(dest)
    for start in starts:
        (parts / str(start)).unlink()


def fetch(line):
    expected, name = line.split()
    dest = CACHE / name
    if dest.is_file() and sha256(dest) == expected:
        return
    if name.endswith(".safetensors"):
        fetch_weights(dest, expected)
        return
    tmp = dest.with_suffix(dest.suffix + ".part")
    for base, options in SOURCES:
        result = subprocess.run([*CURL, *options, "--retry", "2", "-o", str(tmp), f"{base}/{name}"])
        if result.returncode == 0 and sha256(tmp) == expected:
            os.replace(tmp, dest)
            return
    raise RuntimeError(f"Could not download or verify {name}. Run again to retry.")


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    with (CACHE / ".download.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for line in MANIFEST.read_text().splitlines():
            fetch(line)
    print(CACHE)


if __name__ == "__main__":
    main()
