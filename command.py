"""Run a single conversion when the launcher has not found a ready web service."""
import fcntl
import json
import os
from pathlib import Path
import sys
import threading
import time
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import build_opener, ProxyHandler, Request

from inference import load_model, run_generation


def convert(checkpoint, image):
    cache = Path.home() / "Library/Caches/unlimited-svg-mac"
    url = f"http://127.0.0.1:{int(os.environ.get('SVG_PORT', '7861'))}"
    local = build_opener(ProxyHandler({}))
    with (cache / "service.lock").open("a") as lock:
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                # A web server may still be starting, or another one-shot may be finishing.
                try:
                    with local.open(url + "/health", timeout=1) as response:
                        status = json.load(response)
                except (URLError, ValueError, TimeoutError):
                    time.sleep(0.5)
                    continue
                if status.get("model") != "baidu/Unlimited-SVG" or status.get("precision") != "bf16":
                    raise RuntimeError("The local port is in use by another service.")
                request = Request(url + "/generate?" + urlencode({"filename": image.name}), data=image.read_bytes(),
                                  headers={"X-Unlimited-SVG": "1"})
                with local.open(request) as response:
                    return response.read().decode("utf-8")

        model = load_model(checkpoint)
        svg, usage = run_generation(model, image, cancel=threading.Event(), emit=lambda _: None)
        print(f'{usage["completion_tokens"]} tokens · decode {usage["decode_tps"]:.1f} tok/s · '
              f'{usage["seconds"]:.1f} seconds', file=sys.stderr)
        return svg


if __name__ == "__main__":
    checkpoint, image, output = map(Path, sys.argv[1:])
    svg = convert(checkpoint, image)
    with output.open("x", encoding="utf-8") as result:
        result.write(svg)
