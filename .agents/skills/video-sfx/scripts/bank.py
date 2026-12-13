"""Local catalog. Only selected personal recordings are copied into the project."""

import csv
import io
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from media import BUNDLE, RATE, atomic, digest, peak_db, wavclip

CONFIG = (
    Path(os.environ.get("VIDEO_SFX_HOME", Path.home() / ".video-sfx")) / "library.txt"
)


@dataclass
class Sound:
    id: str
    category: str
    title: str
    notes: str
    ms: int
    mark: int
    db: float
    source: str
    path: Path
    sha: str


def builtins():
    sounds = {}
    # design_bank.py regenerates library.csv independently of recorded Foley.
    for name in ("library.csv", "foley.csv"):
        with (BUNDLE / "assets" / name).open(encoding="utf-8-sig", newline="") as f:
            rows = csv.reader(f)
            next(rows)
            for key, cat, title, tags, ms, mark, db, src in rows:
                if key in sounds:
                    raise ValueError(f"内置素材编号重复 {key}")
                path = BUNDLE / "assets/sounds" / (key + ".wav")
                sounds[key] = Sound(
                    key,
                    cat,
                    title,
                    tags,
                    int(ms),
                    int(mark),
                    float(db),
                    src,
                    path,
                    digest(path),
                )
    return sounds


def library_path():
    return Path(CONFIG.read_text(encoding="utf8").strip()) if CONFIG.is_file() else None


def personal(directory=None):
    folder = Path(directory).expanduser().resolve() if directory else library_path()
    if not folder:
        return {}, []
    if not folder.is_dir():
        return {}, ["未找到个人库 " + str(folder)]
    result, errors = {}, []
    for p in sorted(folder.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in {
            ".wav",
            ".mp3",
            ".m4a",
            ".flac",
            ".aiff",
            ".ogg",
        }:
            continue
        try:
            sha = digest(p)
            key = "p-" + sha[:16]
            if key in result:
                continue
            pcm = wavclip(p)
            if peak_db(pcm) < -80:
                raise ValueError("接近静音")
            mark = max(range(len(pcm)), key=lambda i: abs(pcm[i])) // RATE
            result[key] = Sound(
                key,
                "个人",
                p.stem,
                folder.name + " " + str(p.relative_to(folder).parent),
                (len(pcm) + RATE - 1) // RATE,
                mark,
                -29,
                "个人库 · 请确认授权",
                p,
                sha,
            )
        except (ValueError, OSError) as exc:
            errors.append(p.name + " " + str(exc))
    return result, errors


def save_index(root, catalog):
    private = io.StringIO()
    public = io.StringIO()
    a, b = csv.writer(private), csv.writer(public)
    b.writerow(
        [
            "编号",
            "类别",
            "名称",
            "意图",
            "时长ms",
            "落点ms",
            "建议峰值dBFS",
            "来源",
            "SHA256",
        ]
    )
    for s in catalog.values():
        row = [s.id, s.category, s.title, s.notes, s.ms, s.mark, s.db, s.source]
        a.writerow([*row, str(s.path), s.sha])
        b.writerow(
            [
                (
                    "'" + x
                    if isinstance(x, str) and x.startswith(("=", "+", "-", "@"))
                    else x
                )
                for x in row
            ]
            + [s.sha]
        )
    atomic(root / ".sfx/index.csv", private.getvalue())
    atomic(root / "素材目录.csv", "\ufeff" + public.getvalue())


def load_index(root):
    result = {}
    with (root / ".sfx/index.csv").open(encoding="utf8", newline="") as f:
        for key, cat, title, tags, ms, mark, db, src, path, sha in csv.reader(f):
            if not key.isascii() or not key.replace("-", "").isalnum():
                raise ValueError("素材编号无效")
            result[key] = Sound(
                key,
                cat,
                title,
                tags,
                int(ms),
                int(mark),
                float(db),
                src,
                Path(path),
                sha,
            )
    return result


def pin(root, catalog, keys):
    paths = {}
    folder = root / ".sfx/sounds"
    folder.mkdir(exist_ok=True)
    for key in keys:
        s = catalog[key]
        path = folder / (s.id + s.path.suffix.lower())
        if not path.exists():
            if not s.path.is_file() or digest(s.path) != s.sha:
                raise ValueError(f"{key} 已移动或更换，请重新关联个人库。")
            shutil.copyfile(s.path, path)
        if path.is_symlink() or digest(path) != s.sha:
            raise ValueError(f"项目内的 {key} 副本发生变化，需恢复原素材。")
        paths[key] = (path, s.mark)
    return paths
