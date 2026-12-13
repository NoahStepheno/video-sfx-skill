"""Video-clock analysis, evidence extraction, and sample-accurate audio rendering."""

import array
import csv
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BUNDLE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
SR = 48000
RATE = 48  # mono samples per millisecond
HIDE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
EXE = ".exe" if os.name == "nt" else ""


def binary(name):
    if (
        getattr(sys, "frozen", False)
        or (Path(sys.executable).parent / "python312._pth").is_file()
        and BUNDLE.name == "app"
    ):
        p = BUNDLE / "bin" / (name + EXE)
        if not p.is_file():
            raise ValueError("制作台缺少 " + name + "，请重新解压同平台完整工具包。")
        return str(p)
    folders = [BUNDLE / "bin"]
    if not getattr(sys, "frozen", False) and os.environ.get("VIDEO_SFX_BIN"):
        folders.insert(0, Path(os.environ["VIDEO_SFX_BIN"]))
    for directory in folders:
        p = directory / (name + EXE)
        if p.is_file():
            return str(p)
    return shutil.which(name) or name


def run(name, *args, verbose=False):
    flags = ["-nostdin", "-hide_banner", "-y"] if name == "ffmpeg" else []
    cmd = [binary(name), *flags, "-v", "info" if verbose else "error", *map(str, args)]
    try:
        result = subprocess.run(cmd, capture_output=True, creationflags=HIDE, check=False)
    except OSError as e:
        raise ValueError(f"无法启动 {name}，请检查制作台安装包或运行环境。{e}") from e
    logs = result.stderr.decode("utf-8", "replace")
    if result.returncode:
        raise ValueError(f"{name} 失败\n{logs[-1200:]}")
    return logs if verbose else result.stdout


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1024**2), b""):
            h.update(block)
    return h.hexdigest()


def atomic(path, text):
    path = Path(path)
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, encoding="utf-8", delete=False, newline="\n"
    ) as f:
        f.write(text)
    os.replace(f.name, path)


def probe(file):
    raw = run(
        "ffprobe",
        "-protocol_whitelist",
        "file,pipe",
        "-show_streams",
        "-show_format",
        "-of",
        "json",
        file,
    )
    data = json.loads(raw)
    streams = data.get("streams", [])
    v = next(
        (
            s
            for s in streams
            if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")
        ),
        None,
    )
    a = next((s for s in streams if s["codec_type"] == "audio"), None)
    # The player follows the container timeline. With reordered VFR frames, a track's
    # reported duration can even precede its final presentation timestamp.
    duration = float(data["format"].get("duration", 0))
    if not duration:
        start = float(data["format"].get("start_time", 0))
        duration = max(
            (
                float(s.get("duration", 0)) + float(s.get("start_time", start)) - start
                for s in (v, a)
                if s
            ),
            default=0,
        )
    if duration <= 0:
        raise ValueError("媒体没有可用时长")
    return round(duration * 1000), v, a


def video_input(file):
    return ["-copyts", "-start_at_zero", "-protocol_whitelist", "file,pipe", "-i", file]


def frames(file, out, start, length, fps=4):
    """Extract neighboring real frames and report their display timestamps."""
    if not 0 < fps <= 60 or start < 0 or not 0 < length <= 90:
        raise ValueError("抽帧范围错误。每次最多 90 秒，帧率 1 到 60。")
    out.mkdir(parents=True, exist_ok=True)
    vf = (
        f"trim=start={start}:duration={length},"
        f"select='isnan(prev_selected_t)+gte(t-prev_selected_t,{1 / fps - 0.0001})',"
        "scale=640:400:force_original_aspect_ratio=decrease,showinfo"
    )
    info = run(
        "ffmpeg",
        *video_input(file),
        "-vf",
        vf,
        "-an",
        "-fps_mode",
        "passthrough",
        "-q:v",
        "3",
        out / "frame-%04d.jpg",
        verbose=True,
    )
    stamps = re.findall(r"\bn:\s*\d+.*?\bpts_time:\s*([0-9.eE+-]+)", info)
    if not stamps:
        raise ValueError("时间段内没有可用画面")
    atomic(
        out / "帧时间.csv",
        "文件,原片秒\n"
        + "".join(f"frame-{i:04}.jpg,{float(ts):.6f}\n" for i, ts in enumerate(stamps, 1)),
    )
    run(
        "ffmpeg",
        *video_input(file),
        "-vn",
        "-af",
        f"aresample=16000:async=1:first_pts=0,atrim=start={start}:duration={length},asetpts=N/SR/TB",
        "-ac",
        "1",
        out / "原声.wav",
    )
    return len(stamps)


def analyze(file, out, ms):
    """100 ms loudness windows and low-rate visual changes for triage only."""
    raw = run(
        "ffmpeg",
        *video_input(file),
        "-vn",
        "-af",
        "aresample=8000:async=1:first_pts=0",
        "-t",
        ms / 1000,
        "-ac",
        "1",
        "-f",
        "s16le",
        "pipe:1",
    )
    pcm = array.array("h", raw)
    levels, peaks = [], []
    for i in range(0, len(pcm), 800):
        w = pcm[i : i + 800]
        levels.append(round(10 * math.log10(max(1, sum(x * x for x in w) / len(w)) / 32768**2), 1))
        peaks.append(round(20 * math.log10(max(1, max(w), -min(w)) / 32768), 1))
    count = math.ceil(ms / 100)
    levels += [-96] * (count - len(levels))
    peaks += [-96] * (count - len(peaks))
    raw = run(
        "ffmpeg",
        *video_input(file),
        "-an",
        "-vf",
        "fps=5,scale=32:18,format=gray",
        "-pix_fmt",
        "gray",
        "-f",
        "rawvideo",
        "pipe:1",
    )
    size = 32 * 18
    changes = {}
    for i in range(size, len(raw), size):
        diff = sum(abs(a - b) for a, b in zip(raw[i - size : i], raw[i : i + size])) / size
        changes[(i // size) * 200] = round(diff, 1)
    with open(out / "原片分析.csv", "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["原片秒", "原声均方根dB", "原声峰值dB", "画面变化(仅提示)"])
        for i in range(count):
            writer.writerow([i / 10, levels[i], peaks[i], changes.get(i * 100, "")])
    # Sample the whole movie, including intervals with no dialogue.
    interval = max(1, math.ceil(ms / 72000))
    run(
        "ffmpeg",
        *video_input(file),
        "-an",
        "-vf",
        f"fps=1/{interval}:round=up,scale=256:160:force_original_aspect_ratio=decrease,"
        "pad=256:160:(ow-iw)/2:(oh-ih)/2,tile=4x3",
        "-q:v",
        "3",
        out / "概览-%02d.jpg",
    )
    atomic(
        out / "概览说明.md",
        f"按从左到右、从上到下的顺序查看，每格约 {interval} 秒，每页 12 格。"
        "用 inspect 复核实际帧时间。原片分析中的画面变化只提示复看位置。\n",
    )
    return levels, peaks, changes


def wavclip(path):
    samples = array.array(
        "f",
        run(
            "ffmpeg",
            "-protocol_whitelist",
            "file,pipe",
            "-i",
            path,
            "-vn",
            "-ac",
            "1",
            "-ar",
            SR,
            "-t",
            "30",
            "-f",
            "f32le",
            "pipe:1",
        ),
    )
    if not samples or not all(map(math.isfinite, samples)):
        raise ValueError(f"素材没有有效音频 {path.name}")
    return samples


def peak_db(data):
    return 20 * math.log10(max(1e-8, max(data, default=0), -min(data, default=0)))


def render_stem(cues, target, start, end, paths):
    """Crop in the project clock AFTER shaping each clip, including crossing tails."""
    cache, active = {}, []
    for cue in cues:
        if cue.sound == "-":
            continue
        path, mark = paths[cue.sound]
        begin = (cue.at - mark) * RATE
        if begin >= end * RATE or begin + 30 * SR <= start * RATE:
            continue
        if path not in cache:
            pcm = wavclip(path)
            db = peak_db(pcm)
            if db < -80:
                raise ValueError("素材接近静音 " + path.name)
            cache[path] = pcm, db
        pcm, db = cache[path]
        duration = len(pcm)
        if cue.length:
            duration = min(duration, cue.length * RATE)
        if mark * RATE >= duration:
            raise ValueError(cue.id + " 素材重音已超出裁切区间")
        active.append((begin, begin + duration, pcm, 10 ** ((cue.db - db) / 20), cue))
    # Stream 1 s blocks. No global normalisation or randomness on re-export.
    high = -160
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        raw = Path(temp) / "stem.f32"
        with raw.open("wb") as f:
            for left in range(start * RATE, end * RATE, SR):
                right = min(end * RATE, left + SR)
                block = array.array("f", [0]) * (right - left)
                for first, last, pcm, gain, cue in active:
                    lo, hi = max(left, first), min(right, last)
                    if hi <= lo:
                        continue
                    fi, fo = max(1, cue.fade_in * RATE), max(1, cue.fade_out * RATE)
                    for i in range(lo, hi):
                        pos = i - first
                        block[i - left] += pcm[pos] * gain * min(1, pos / fi, (last - 1 - i) / fo)
                db = peak_db(block)
                high = max(high, db)
                if db >= -0.2:
                    raise ValueError(f"音效在 {left / SR:.1f} 秒附近过载，请降低重叠音效的音量。")
                block.tofile(f)
        run("ffmpeg", "-f", "f32le", "-ar", SR, "-ac", "1", "-i", raw, "-c:a", "pcm_s24le", target)
    return high


def mux(file, stem, dest, start, end, full):
    secs = (end - start) / 1000
    # Preserve the source track's delay relative to the container clock.
    graph = (
        f"[0:a:0]aresample=48000:async=1:first_pts=0,atrim=start_sample={start * RATE}:"
        f"end_sample={end * RATE},asetpts=N/SR/TB,apad=whole_len={(end - start) * RATE},"
        "aformat=sample_fmts=fltp:channel_layouts=stereo[base];"
        "[1:a:0]pan=stereo|c0=c0|c1=c0[sfx];"
        "[base][sfx]amix=inputs=2:duration=first:normalize=0,"
        "alimiter=limit=0.96:level=0:latency=1[mix]"
    )
    # Keep trimmed audio and video on separate demux passes, including long lead-ins.
    mix = dest.parent / ".mix.m4a"
    run(
        "ffmpeg",
        *video_input(file),
        "-i",
        stem,
        "-filter_complex",
        graph,
        "-map",
        "[mix]",
        "-t",
        secs,
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        mix,
    )
    args = [*video_input(file), "-i", mix, "-map", "0:v:0", "-map", "1:a:0"]
    if full:
        args += ["-c:v", "copy"]
    else:
        args += [
            "-vf",
            (
                f"trim=start={start / 1000}:end={end / 1000},setpts=PTS-{start / 1000}/TB,"
                "scale=trunc(iw/2)*2:trunc(ih/2)*2"
            ),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "veryfast",
            "-crf",
            "18",
            "-fps_mode",
            "vfr",
        ]
    run("ffmpeg", *args, "-t", secs, "-c:a", "copy", "-movflags", "+faststart", dest)
    mix.unlink()
    got, video, audio = probe(dest)
    audio_ms = round(1000 * float((audio or {}).get("duration", 0)))
    if (
        not video
        or not audio
        or abs(got - (end - start)) > 180
        or abs(audio_ms - (end - start)) > 100
    ):
        raise ValueError(
            f"预览的音画或时长异常，期望 {end - start} ms，实际 {got} ms。请复核片源。"
        )
    return got
