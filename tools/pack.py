"""Assemble local preview packages. Build from the repository root with the maintainer venv."""

import argparse
import hashlib
import os
import shutil
import subprocess as sp
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
BUILD = ROOT / ".build"
DIST = ROOT / "dist"
SKILL = ROOT / ".agents/skills/video-sfx"
BUILD.mkdir(exist_ok=True)
DIST.mkdir(exist_ok=True)


def run(*args, **kwargs):
    sp.run([str(x) for x in args], check=True, **kwargs)


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(name, url, expected):
    path = BUILD / name
    if not path.exists():
        run("curl", "-fLSs", "--retry", "2", url, "-o", path)
    if sha(path) != expected:
        raise RuntimeError(f"校验失败 {name}，请检查上游版本")
    return path


def archive(source, name):
    with ZipFile(DIST / name, "w", compression=ZIP_DEFLATED, compresslevel=5) as z:
        for path in sorted(source.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts and path.name != ".DS_Store":
                z.write(path, path.relative_to(source.parent))


def stage(name):
    path = BUILD / "packages" / name
    if path.exists():
        shutil.rmtree(path)
    (path / "licenses").mkdir(parents=True)
    shutil.copyfile(ROOT / "LICENSE", path / "licenses/VideoSFX.txt")
    shutil.copyfile(SKILL / "assets/README.md", path / "licenses/Audio-Credits.md")
    for catalog in ("library.csv", "foley.csv"):
        shutil.copyfile(SKILL / "assets" / catalog, path / "licenses" / catalog)
    shutil.copyfile(ROOT / "tools/使用说明.md", path / "使用说明.md")
    return path


def move(source):
    dest = DIST / source.name
    if dest.exists():
        # Only replace an earlier tool-generated build, never an arbitrary folder.
        if not (dest / "licenses").is_dir() or not (dest / "使用说明.md").is_file():
            raise ValueError(f"unexpected existing path {dest}")
        dest.rename(BUILD / ("previous-" + source.name + "-" + os.urandom(5).hex()))
    source.rename(dest)
    return dest


def mac():
    out = stage("VideoSFX-macOS-arm64")
    if not (BUILD / "macbin/ffmpeg").exists() or not (BUILD / "x264-arm64/COPYING").exists():
        run("sh", "tools/build-media-mac.sh")
    work = BUILD / "freeze"
    run(
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--windowed",
        "--name",
        "VideoSFX",
        "--target-arch",
        "arm64",
        "--osx-bundle-identifier",
        "local.video-sfx.studio",
        "--distpath",
        work / "output",
        "--workpath",
        work / "working",
        "--specpath",
        work,
        "--add-data",
        str(SKILL / "assets") + ":assets",
        "--add-data",
        str(SKILL / "scripts/studio.html") + ":.",
        "--add-binary",
        str(BUILD / "macbin/ffmpeg") + ":bin",
        "--add-binary",
        str(BUILD / "macbin/ffprobe") + ":bin",
        SKILL / "scripts/sfx.py",
    )
    app = out / "VideoSFX.app"
    run("ditto", work / "output/VideoSFX.app", app)
    run("codesign", "--force", "--deep", "--sign", "-", app)
    run("codesign", "--verify", "--deep", "--strict", app)
    run(
        app / "Contents/MacOS/VideoSFX",
        "doctor",
        cwd="/",
        env={**os.environ, "PATH": "/nonexistent"},
    )
    lic = out / "licenses"
    for source, name in [
        (BUILD / "ffmpeg-8.0.1/COPYING.GPLv2", "FFmpeg.txt"),
        (
            BUILD / "x264-arm64/COPYING",
            "x264.txt",
        ),
        (
            Path(sys.base_prefix)
            / f"lib/python{sys.version_info.major}.{sys.version_info.minor}/LICENSE.txt",
            "Python.txt",
        ),
        (
            next(
                Path(sys.prefix).glob(
                    "lib/python*/site-packages/pyinstaller-*.dist-info/licenses/COPYING.txt"
                )
            ),
            "PyInstaller.txt",
        ),
        (ROOT / "tools/build-media-mac.sh", "build-media-mac.sh"),
    ]:
        shutil.copyfile(source, lic / name)
    out = move(out)
    run("ditto", "-c", "-k", "--keepParent", out, DIST / (out.name + ".zip"))


def win():
    py = download(
        "winpython.zip",
        "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip",
        "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3",
    )
    ff = download(
        "winffmpeg.zip",
        "https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-9.1-essentials_build.zip",
        "b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd",
    )
    out = stage("VideoSFX-Windows-x64")
    app = out / "app"
    for folder in ["assets", "scripts"]:
        shutil.copytree(
            SKILL / folder,
            app / folder,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"),
        )
    (app / "bin").mkdir()
    with ZipFile(py) as z:
        z.extractall(out / "runtime")
    (out / "runtime/python312._pth").write_text(
        "python312.zip\n.\n../app/scripts\n", encoding="ascii"
    )
    with ZipFile(ff) as z:
        for item in ["bin/ffmpeg.exe", "bin/ffprobe.exe", "LICENSE", "README.txt"]:
            target = (
                app / item if item.startswith("bin/") else out / "licenses" / ("FFmpeg-" + item)
            )
            with z.open("ffmpeg-9.1-essentials_build/" + item) as f, target.open("wb") as g:
                shutil.copyfileobj(f, g)
    shutil.copyfile(
        Path(sp.check_output(["go", "env", "GOROOT"], text=True).strip()) / "LICENSE",
        out / "licenses/Go.txt",
    )
    for mode, name in [("-H=windowsgui -X main.gui=yes", "VideoSFX"), ("", "VideoSFX-CLI")]:
        run(
            "go",
            "build",
            "-trimpath",
            "-ldflags=-s -w " + mode,
            "-o",
            out / (name + ".exe"),
            "tools/launcher.go",
            env={**os.environ, "GOOS": "windows", "GOARCH": "amd64", "CGO_ENABLED": "0"},
        )
    for path in out.rglob("*.exe"):
        with path.open("rb") as f:
            f.seek(60)
            f.seek(int.from_bytes(f.read(4), "little"))
            assert f.read(6) == b"PE\0\0\x64\x86", path
    out = move(out)
    archive(out, out.name + ".zip")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("targets", nargs="*", default=["skill", "mac", "win"])
    for target in parser.parse_args().targets:
        {"skill": lambda: archive(SKILL, "video-sfx-skill.zip"), "mac": mac, "win": win}[target]()
    (DIST / "SHA256SUMS.txt").write_text(
        "".join(sha(p) + "  " + p.name + "\n" for p in sorted(DIST.glob("*.zip")))
    )
