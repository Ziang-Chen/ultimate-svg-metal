#!/bin/bash
set -euo pipefail

project="$(cd "$(dirname "$0")" && pwd)"
if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
    cat <<'HELP'
Usage: bash Run.command [command]
  install [bf16|q8|q4|all ...]           Choose and download weights
  models [--json]                        List installed and active weights
  serve [--weights bf16|q8|q4]           Start the local workbench (default)
  switch bf16|q8|q4                      Switch the running model
  convert INPUT [OUTPUT] [--weights ID]  Convert an image to SVG
  INPUT [OUTPUT]                         Shorthand for convert
HELP
    exit 0
fi
if [[ "$(uname -s)/$(uname -m)" != "Darwin/arm64" ]]; then
    echo "This launcher requires an Apple Silicon Mac and a native arm64 terminal." >&2
    exit 1
fi
cache="$HOME/Library/Caches/unlimited-svg-mac"
uv_version=0.13.12
uv_bin="$cache/uv-$uv_version"
mkdir -p "$cache"
if [[ ! -x "$uv_bin" ]]; then
    echo "Installing the standalone uv launcher…" >&2
    tmp="$(mktemp -d "$cache/uv.XXXXXXXX")"
    trap 'rm -rf "$tmp"' EXIT
    /usr/bin/curl -fLsS --retry 3 --proto '=https' --proto-redir '=https' \
        "https://github.com/astral-sh/uv/releases/download/$uv_version/uv-aarch64-apple-darwin.tar.gz" -o "$tmp/uv.tgz"
    (cd "$tmp" && echo "d905e1a64548255c3ed1235fc933e5f7d0d5b7351d2b458c715d47577fe1412c  uv.tgz" | /usr/bin/shasum -a 256 -c -)
    /usr/bin/tar -xzf "$tmp/uv.tgz" -C "$tmp" uv-aarch64-apple-darwin/uv
    mv -f "$tmp/uv-aarch64-apple-darwin/uv" "$uv_bin"
fi

echo "Preparing the pinned Python environment…" >&2
UV_PROJECT_ENVIRONMENT="$project/.venv" "$uv_bin" sync --locked --project "$project" --python 3.12.16 --system-certs
export PYTHONPATH="$project${PYTHONPATH:+:$PYTHONPATH}"
exec "$project/.venv/bin/python" -P -m backend.command "$@"
