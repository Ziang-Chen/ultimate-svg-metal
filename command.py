"""Install weights, manage the local service or convert an image from the terminal."""
import argparse
import asyncio
import errno
import fcntl
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import build_opener, ProxyHandler, Request

from checkpoint import VARIANTS, ensure_checkpoint, is_installed

ROOT = Path(__file__).resolve().parent
CACHE = Path.home() / "Library/Caches/unlimited-svg-mac"
PREFERENCE = CACHE / "preferred-weight"
MODEL = "baidu/Unlimited-SVG"
CLIENT = build_opener(ProxyHandler({}))


def service_url():
    port = int(os.environ.get("SVG_PORT", "7861"))
    if not 1 <= port <= 65535:
        raise ValueError("SVG_PORT must be between 1 and 65535.")
    return f"http://127.0.0.1:{port}"


def request(path, *, data=None, timeout=None):
    req = Request(service_url() + path, data=data, headers={"X-Unlimited-SVG": "1"})
    try:
        return CLIENT.open(req, timeout=timeout)
    except HTTPError as exc:
        try:
            detail = json.load(exc).get("detail")
        except (ValueError, AttributeError):
            detail = None
        raise RuntimeError(str(detail or f"Local service returned HTTP {exc.code}.")) from exc


def health():
    try:
        with request("/health", timeout=3) as response:
            state = json.load(response)
    except URLError as exc:
        if getattr(exc.reason, "errno", None) == errno.ECONNREFUSED:
            return None
        raise
    if not isinstance(state, dict) or state.get("model") != MODEL:
        raise RuntimeError(f"Another application is listening at {service_url()}.")
    return state


def installed():
    return [key for key in VARIANTS if is_installed(key)]


def preferred():
    try:
        key = PREFERENCE.read_text().strip()
    except FileNotFoundError:
        key = None
    if key in VARIANTS and is_installed(key):
        return key
    return next(iter(installed()), "bf16")


def install(keys):
    if not keys:
        if sys.stdin.isatty():
            options = list(VARIANTS)
            print("Choose which weights to download.", file=sys.stderr)
            for n, key in enumerate(options, 1):
                variant = VARIANTS[key]
                size = sum(variant.sizes.values()) / 1e9
                print(f"  {n}. {variant.label} ({size:.2f} GB)", file=sys.stderr)
            print(f"  {len(options) + 1}. All versions", file=sys.stderr)
            choice = input("Selection [1]: ").strip().lower() or "1"
            choices = {str(n): [key] for n, key in enumerate(options, 1)}
            choices[str(len(options) + 1)] = ["all"]
            keys = choices.get(choice, choice.replace(",", " ").split())
        else:
            keys = ["bf16"]
    if any(key not in VARIANTS and key != "all" for key in keys):
        raise ValueError("Choose " + ", ".join(VARIANTS) + " or all.")
    keys = list(VARIANTS) if "all" in keys else list(dict.fromkeys(keys))
    if not keys:
        raise ValueError("Choose at least one weight version.")
    for key in keys:
        checkpoint = ensure_checkpoint(key)
        print(f"{key.upper()} is ready at {checkpoint}", file=sys.stderr)
    CACHE.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=CACHE, delete=False) as record:
        record.write(keys[0] + "\n")
    os.replace(record.name, PREFERENCE)
    return keys[0]


def switch(key):
    with request(f"/api/models/{key}", data=b"") as response:
        return json.load(response)


def serve(key):
    state = health()
    while state and state.get("state") == "switching" and key is not None:
        time.sleep(0.5)
        state = health()
    if state is not None:
        if key is None and state.get("state") == "offline":
            key = preferred() if installed() else install([])
        if key and key != state.get("precision"):
            switch(key)
        print(f"Workbench: {service_url()}")
        return
    if key is None:
        key = preferred() if installed() else install([])
    if not is_installed(key):
        ensure_checkpoint(key)
    print(f"Workbench: {service_url()} ({key.upper()}). Press Ctrl-C to stop.", flush=True)
    os.execv(sys.executable, [sys.executable, str(ROOT / "serve.py"), key])


def show_models(as_json):
    if health() is not None:
        with request("/api/models", timeout=5) as response:
            result = json.load(response)
    else:
        result = {"active": None, "state": "offline", "models": [
            {"id": key, "label": key.upper(), "installed": is_installed(key)} for key in VARIANTS
        ]}
    if as_json:
        print(json.dumps(result))
        return
    for model in result["models"]:
        state = "installed" if model["installed"] else "available to install"
        if model["id"] == result["active"]:
            state += ", active"
        print(f"{model['id']:<8}{state}")


def remote_convert(image, key, state):
    if key is None and state.get("state") == "offline":
        key = preferred()
    if key and state.get("precision") != key:
        switch(key)
    query = {"filename": image.name}
    if key:
        query["precision"] = key
    with request("/generate?" + urlencode(query), data=image.read_bytes()) as response:
        svg = response.read()
        tokens = response.headers.get("X-Output-Tokens")
        rate = response.headers.get("X-Decode-TPS")
        seconds = response.headers.get("X-Generation-Seconds")
        if tokens and rate and seconds:
            print(f"{tokens} tokens · decode {rate} tok/s · {seconds} s", file=sys.stderr)
        return svg


async def standalone_convert(image, key):
    from model_service import JobError, ModelService
    path = ensure_checkpoint(key)
    service = ModelService()
    try:
        await service.start(key, path)
        svg, usage = await service.generate("cli", image.read_bytes(), {}, lambda _: None)
    except JobError as exc:
        raise RuntimeError(str(exc)) from exc
    finally:
        await service.close()
    print(f'{usage["completion_tokens"]} tokens · decode {usage["decode_tps"]:.2f} tok/s · '
          f'{usage["seconds"]:.2f} s', file=sys.stderr)
    return svg.encode("utf-8")


def convert(image, key):
    CACHE.mkdir(parents=True, exist_ok=True)
    with (CACHE / "service.lock").open("a+") as lock:
        while True:
            state = health()
            if state is not None:
                if state.get("state") == "switching":
                    time.sleep(0.5)
                    continue
                return remote_convert(image, key, state)
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                lock.seek(0)
                ownership = lock.read().strip()
                port = ownership.removeprefix("port=")
                if ownership.startswith("port=") and port.isdecimal() and int(port) != int(os.environ.get("SVG_PORT", "7861")):
                    raise RuntimeError(f"The model service is on port {port}. Set SVG_PORT={port} to use it.")
                time.sleep(0.5)
                continue
            lock.truncate(0)
            return asyncio.run(standalone_convert(image, key or preferred()))


def save_conversion(image, output, key):
    if not image.is_file():
        raise ValueError(f"Input image not found: {image}")
    if image.stat().st_size > 32 * 1024 * 1024:
        raise ValueError("Image exceeds 32 MB.")
    if output is not None and os.path.lexists(output):
        raise ValueError(f"Output already exists: {output}")
    target = output or image.with_name(image.stem + "-vector.svg")
    if not target.parent.is_dir():
        raise ValueError(f"Output directory does not exist: {target.parent}")
    svg = convert(image, key)
    # Publish complete bytes atomically, even when concurrent jobs choose the same name.
    with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".unlimited-svg-") as tmp:
        tmp.write(svg)
        tmp.flush()
        suffix = 1
        while True:
            chosen = target if suffix == 1 else target.with_name(f"{target.stem}-{suffix}{target.suffix}")
            try:
                os.link(tmp.name, chosen)
                break
            except FileExistsError:
                if output is not None:
                    raise ValueError(f"Output already exists: {output}") from None
                suffix += 1
    print(f"Saved {chosen}")


def main(argv):
    if argv[:1] == ["model-worker"]:
        from model_service import worker_main
        raise SystemExit(worker_main(*argv[1:]))
    parser = argparse.ArgumentParser(prog="bash Run.command", description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    p = subs.add_parser("install", help="download and verify one or more weight versions")
    p.add_argument("weights", nargs="*", metavar="WEIGHT", help=" | ".join([*VARIANTS, "all"]))
    p = subs.add_parser("models", help="show available, installed and active weights")
    p.add_argument("--json", action="store_true")
    p = subs.add_parser("serve", help="start the local workbench")
    p.add_argument("--weights", choices=VARIANTS, help="weight version to load")
    p = subs.add_parser("switch", help="switch the running service to an installed weight version")
    p.add_argument("weights", choices=VARIANTS)
    p = subs.add_parser("convert", help="convert one image and save its SVG")
    p.add_argument("image", type=Path)
    p.add_argument("output", type=Path, nargs="?")
    p.add_argument("--weights", choices=VARIANTS, help="use this weight version")
    if not argv:
        argv = ["serve"]
    elif not argv[0].startswith("-") and argv[0] not in subs.choices:
        argv = ["convert", *argv]
    args = parser.parse_args(argv)
    if args.action == "install":
        install(args.weights)
    elif args.action == "models":
        show_models(args.json)
    elif args.action == "serve":
        serve(args.weights)
    elif args.action == "switch":
        if health() is None:
            raise RuntimeError("Start the service with 'bash Run.command serve' first.")
        result = switch(args.weights)
        print(f"Active weights: {result['active']}")
    elif args.action == "convert":
        save_conversion(args.image, args.output, args.weights)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (ValueError, RuntimeError, OSError) as error:
        sys.exit(str(error))
    except (KeyboardInterrupt, EOFError):
        sys.exit(130)
