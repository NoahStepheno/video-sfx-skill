#!/bin/sh
set -eu
here=$(cd "$(dirname "$0")" && pwd)
for app in "$here/../../../../dist/VideoSFX-macOS-arm64/VideoSFX.app" "/Applications/VideoSFX.app" "$HOME/Applications/VideoSFX.app"; do
    if test -x "$app/Contents/MacOS/VideoSFX" && test -z "${VIDEO_SFX_BIN:-}"; then
        exec "$app/Contents/MacOS/VideoSFX" "$@"
    fi
done
if ! command -v python3 >/dev/null || ! python3 -c 'import sys;sys.exit(sys.version_info<(3,9))' 2>/dev/null; then
    echo "请使用自带环境的 VideoSFX.app，或安装 Python 3.9+ https://www.python.org/downloads/" >&2
    exit 1
fi
for item in ffmpeg ffprobe; do
    if ! command -v "$item" >/dev/null && ! test -x "${VIDEO_SFX_BIN:-/nonexistent}/$item"; then
        echo "缺少 $item，请解压完整制作台或从 https://ffmpeg.org/download.html 安装 FFmpeg 与 FFprobe 后复检。" >&2
        exit 1
    fi
done
exec python3 "$here/sfx.py" "$@"
