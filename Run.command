#!/bin/bash
set -euo pipefail

project="$(cd "$(dirname "$0")" && pwd)"
if [[ "$(uname -s)/$(uname -m)" != "Darwin/arm64" ]]; then
    echo "This launcher requires an Apple Silicon Mac and a native arm64 terminal." >&2
    exit 1
fi
if [[ $# -gt 2 || "${1:-}" == "--help" ]]; then
    echo "Usage: ./Run.command [input-image [output.svg]]"
    [[ $# -le 2 ]] && exit 0 || exit 2
fi
if [[ $# -gt 0 ]]; then
    input="$1"
    [[ -f "$input" ]] || { echo "Input image not found: $input" >&2; exit 1; }
    filename="$(basename "$input")"
    output="${2:-$(dirname "$input")/${filename%.*}-vector.svg}"
    [[ -d "$(dirname "$output")" ]] || { echo "Output directory does not exist: $output" >&2; exit 1; }
    if [[ -e "$output" ]]; then
        if [[ $# -eq 2 ]]; then
            echo "Output already exists. Choose another name: $output" >&2
            exit 1
        fi
        stem="${output%.svg}"
        i=2
        while [[ -e "$stem-$i.svg" ]]; do i=$((i+1)); done
        output="$stem-$i.svg"
    fi
fi

url="http://127.0.0.1:${SVG_PORT:-7861}"
if /usr/bin/curl --noproxy '*' -fsS --max-time 2 "$url/health" 2>/dev/null | /usr/bin/grep -Fq '"model":"baidu/Unlimited-SVG","precision":"bf16"'; then
    if [[ $# -eq 0 ]]; then
        echo "Local model ready at $url"
    else
        echo "Using the resident Metal model…"
        result="$(mktemp "$(dirname "$output")/.unlimited-svg.XXXXXXXX")"
        trap 'rm -f "$result"' EXIT
        /usr/bin/curl --noproxy '*' -fsS -H 'X-Unlimited-SVG: 1' \
            --url-query "filename=$filename" --data-binary "@$input" "$url/generate" -o "$result"
        # Atomic, no-clobber publication even if two callers chose the same name.
        /bin/ln "$result" "$output"
        echo "Saved $output"
    fi
    exit 0
fi

cache="$HOME/Library/Caches/unlimited-svg-mac"
uv_version=0.13.12
uv_bin="$cache/uv-$uv_version"
mkdir -p "$cache"
if [[ ! -x "$uv_bin" ]]; then
    echo "Installing the standalone uv launcher…"
    tmp="$(mktemp -d "$cache/uv.XXXXXXXX")"
    trap 'rm -rf "$tmp"' EXIT
    /usr/bin/curl -fLsS --retry 3 --proto '=https' --proto-redir '=https' \
        "https://github.com/astral-sh/uv/releases/download/$uv_version/uv-aarch64-apple-darwin.tar.gz" -o "$tmp/uv.tgz"
    (cd "$tmp" && echo "d905e1a64548255c3ed1235fc933e5f7d0d5b7351d2b458c715d47577fe1412c  uv.tgz" | /usr/bin/shasum -a 256 -c -)
    /usr/bin/tar -xzf "$tmp/uv.tgz" -C "$tmp" uv-aarch64-apple-darwin/uv
    mv -f "$tmp/uv-aarch64-apple-darwin/uv" "$uv_bin"
fi

echo "Preparing the pinned Python environment and verifying the checkpoint…"
UV_PROJECT_ENVIRONMENT="$project/.venv" "$uv_bin" sync --locked --project "$project" --python 3.12.16 --system-certs
model="$("$project/.venv/bin/python" "$project/checkpoint.py")"
if [[ $# -eq 0 ]]; then
    echo "Local workbench: http://127.0.0.1:${SVG_PORT:-7861} (keep this terminal open; press Ctrl-C to stop)"
    exec "$project/.venv/bin/python" "$project/serve.py" "$model"
fi
echo "Generating on the local Metal GPU…"
"$project/.venv/bin/python" "$project/command.py" "$model" "$input" "$output"
echo "Saved $output"
