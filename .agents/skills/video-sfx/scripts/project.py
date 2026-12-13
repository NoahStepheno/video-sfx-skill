"""One Markdown timeline, immutable export revisions, private reproducibility data."""

import csv
import io
import re
import tempfile
from datetime import datetime
from hashlib import sha256
from pathlib import Path

import bank
from media import RATE, analyze, atomic, digest, mux, probe, render_stem
from story import (
    HEADER,
    STYLES,
    Cue,
    apply_actions,
    columns,
    design,
    match_shots,
    merged,
    parse_score,
    patch_cue,
    read_text,
    stamp,
    subtitles,
    write_score,
)

SCORE = "音效分镜.md"
MERGE = "视频分镜（含音效）.md"
STATE = "制作记录.md"


def asset(path, ext):
    p = Path(path).expanduser().resolve()
    if not p.is_file() or p.suffix.lower() != ext:
        raise ValueError(f"请选择现有的 {ext} 文件，当前为 {p.name}")
    return p


def board_text(path):
    if not path:
        return ""
    text = read_text(asset(path, ".md")).replace("\r\n", "\n")
    if "<!-- video-sfx " in text or not text.strip():
        raise ValueError("请选择原始视频分镜 Markdown，避免重复合并。音效分镜请使用 import。")
    return text


def checkpoints(subs, offset, duration, analysis):
    levels, _, _ = analysis
    lines = [
        "# 原片校时",
        "",
        f"视频时长 {stamp(duration)}，字幕偏移 {offset:+d} ms。请对照下列位置听台词、核对画面。",
        "",
    ]
    for i in sorted({0, len(subs) // 2, len(subs) - 1}):
        s = subs[i]
        a = max(0, s.start + offset)
        b = min(duration, s.end + offset)
        flag = (
            "片段电平低，复核版本和偏移"
            if max(levels[a // 100 : (b + 99) // 100] or [-96]) < -48
            else "需听原声确认"
        )
        lines.append(f"- {stamp(a)} – {stamp(b)}　{s.text}　{flag}")
    lines += ["", "电平只能辅助排查静音，不能证明台词与视频相符。多处错版时先换回同版字幕。"]
    return "\n".join(lines) + "\n"


def create(movie, srt, out=None, board=None, offset=0, library=None, style=None, actions=None):
    movie, srt = asset(movie, ".mp4"), asset(srt, ".srt")
    root = Path(out).expanduser().resolve() if out else movie.with_name(movie.stem + "-音效制作")
    subtext = read_text(srt).replace("\r\n", "\n")
    subs = subtitles(subtext)
    if len({x.id for x in subs}) != len(subs):
        raise ValueError("SRT 序号重复，请在字幕副本中改为唯一编号。")
    text = board_text(board)
    fingerprint = digest(movie)
    sig = sha256((fingerprint + "\n" + str(offset) + "\n" + subtext).encode()).hexdigest()
    if (root / ".sfx/project.csv").is_file():
        project = Project(root)
        if sig != project.signature:
            raise ValueError("此目录已有其他视频、字幕或偏移版本。请另选输出目录，旧版已保留。")
        if style and style != project.style:
            raise ValueError("此项目已有其他风格，请另选输出目录做对照。")
        if library:
            project.refresh(library)
        if actions:
            project.load_actions(actions)
        project.movie = movie
        project.store()
        project.save(project.body, "继续项目")
        if board and text != project.board:
            project.update_board(text)
        return project
    style = style or "restrained"
    if style not in STYLES or (actions and style != "tech"):
        raise ValueError("请检查风格。动作表仅适用于 --style tech")
    if root.exists() and any(root.iterdir()):
        raise ValueError("请选择空的输出目录或现有音效项目。")
    duration, v, a = probe(movie)
    if not v or not a:
        raise ValueError("需要带口播音轨的 MP4")
    if max(s.end for s in subs) + offset > duration + 500:
        raise ValueError("字幕结束时间超出片尾 0.5 秒以上，请确认片源版本或校准偏移。")
    root.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        stage = Path(tmp) / "work"
        hidden = stage / ".sfx"
        evidence = stage / "核对"
        hidden.mkdir(parents=True)
        evidence.mkdir()
        atomic(hidden / "原字幕.srt", subtext)
        atomic(hidden / "原分镜.md", text)
        buf = io.StringIO()
        csv.writer(buf).writerow([movie, fingerprint, sig, offset, duration])
        atomic(hidden / "project.csv", buf.getvalue())
        catalog = bank.builtins()
        custom, errors = bank.personal(library)
        if errors:
            atomic(stage / "素材提示.txt", "\n".join(errors))
        if library and not Path(library).expanduser().is_dir():
            raise ValueError("请检查个人库路径")
        bank.pin(stage, catalog, catalog)
        catalog.update(custom)
        bank.save_index(stage, catalog)
        analysis = analyze(movie, evidence, duration)
        atomic(
            evidence / "校时.md",
            checkpoints(subs, offset, duration, analysis)
            + f"\n视频流起点 {v.get('start_time', '未知')} s，音频流起点 {a.get('start_time', '未知')} s。\n",
        )
        if style == "tech":
            atomic(hidden / "style.txt", style)
        cues = design(subs, text, duration, catalog, offset, analysis, style)
        body = write_score(subs, cues, sig, offset, style)
        atomic(stage / STATE, "# 制作记录\n\n")
        project = Project(stage)
        project.save(body, f"初稿 · {STYLES[style]} · 待核对原声和画面")
        if actions:
            project.load_actions(actions)
        if root.exists():
            root.rmdir()  # empty destination only
        stage.rename(root)
    return Project(root)


class Project:
    def __init__(self, root):
        self.root = Path(root).expanduser().resolve()
        self.hidden = self.root / ".sfx"
        if not (self.hidden / "project.csv").is_file():
            raise ValueError("请选择含音效分镜的项目目录。")
        with (self.hidden / "project.csv").open(encoding="utf8", newline="") as f:
            path, self.sha, self.signature, offset, duration = next(csv.reader(f))
        style = self.hidden / "style.txt"
        self.style = read_text(style).strip() if style.exists() else "restrained"
        if self.style not in STYLES:
            raise ValueError("未知的项目风格")
        self.movie = Path(path)
        # When copied alongside the original, a project can move between macOS and Windows.
        local = self.root.parent / path.replace(chr(92), "/").rsplit("/", 1)[-1]
        if not self.movie.is_file() and local.is_file() and digest(local) == self.sha:
            self.movie = local
        self.duration, self.offset = int(duration), int(offset)
        self.subs = subtitles(read_text(self.hidden / "原字幕.srt"))
        self.board = read_text(self.hidden / "原分镜.md")
        self.catalog = bank.load_index(self.root)
        self.body = read_text(self.root / SCORE) if (self.root / SCORE).is_file() else ""
        self.versions = self.root / "版本"
        self.versions.mkdir(exist_ok=True)

    def load_actions(self, path):
        """Seed a tech draft once. Further revisions belong to the Markdown score."""
        if self.style != "tech":
            raise ValueError("动作表仅适用于 --style tech")
        text = read_text(asset(path, ".csv")).replace("\r\n", "\n")
        marker = self.hidden / "actions.sha256"
        fingerprint = sha256(text.encode()).hexdigest()
        if marker.exists() and read_text(marker) == fingerprint:
            return
        if (
            marker.exists()
            or self.version != "v0001"
            or self.body != read_text(self.current / SCORE)
        ):
            raise ValueError("已有动作或手改，请用 edit 或修改分镜，重新试排请另选目录。")
        cues = apply_actions(self.validate(self.body), text, self.catalog)
        body = write_score(self.subs, cues, self.signature, self.offset, self.style)
        self.save(body, "按已核对动作生成科技口播候选")
        atomic(marker, fingerprint)

    def store(self):
        buf = io.StringIO()
        csv.writer(buf).writerow([self.movie, self.sha, self.signature, self.offset, self.duration])
        atomic(self.hidden / "project.csv", buf.getvalue())

    def verify(self):
        if not self.movie.is_file() or self.sha != digest(self.movie):
            raise ValueError(
                "原片已移动或内容改变。移动后用同一 MP4 和 SRT 重新关联，换版需另建项目。"
            )

    def listen(self, key):
        if key not in self.catalog:
            raise ValueError("素材编号不在当前项目目录内。")
        sound = self.catalog[key]
        dest = self.root / "核对" / f"试听-{key}.wav"
        paths = bank.pin(self.root, self.catalog, [key])
        cue = Cue("试听", "-", "-", "", sound.mark, key, -15, 0, 2, 40, "单独试听")
        render_stem([cue], dest, 0, sound.ms, paths)
        return dest

    def refresh(self, library):
        if not Path(library).expanduser().is_dir():
            raise ValueError("找不到个人库")
        extra, errors = bank.personal(library)
        self.catalog.update(extra)
        bank.save_index(self.root, self.catalog)
        return f"已索引 {len(extra)} 个个人声音。\n" + "\n".join(errors)

    def log(self, note):
        log = self.root / STATE
        atomic(
            log,
            read_text(log)
            + f"- {datetime.now():%Y-%m-%d %H:%M:%S}　{self.version}　{note.strip().replace(chr(10), ' ')}\n",
        )

    @property
    def version(self):
        return max(
            (p.name for p in self.versions.glob("v[0-9][0-9][0-9][0-9]*") if (p / SCORE).is_file()),
            default="v0000",
        )

    @property
    def current(self):
        return self.versions / self.version

    def validate(self, body):
        if f"<!-- video-sfx {self.signature} -->" not in body:
            raise ValueError("分镜与本项目的 MP4、SRT 或偏移不匹配。请核对版本及项目标记。")
        refs = {s.id for s in self.subs}
        cues = parse_score(body, self.duration, self.catalog, refs)
        missing = refs - {x for c in cues for x in c.refs.split(",")}
        if missing:
            raise ValueError(
                "缺少字幕的音效记录，请用 - 表示留白。涉及 " + ",".join(sorted(missing)[:8])
            )
        expected = [[s.id, stamp(s.start) + " – " + stamp(s.end), s.text] for s in self.subs]
        rows = [
            columns(l)
            for l in body.splitlines()
            if l.startswith("|") and len(columns(l)) == 3 and columns(l)[0].isdigit()
        ]
        if rows != expected:
            raise ValueError("原始台词、编号或时间有变，请只修改音效表与段落说明。")
        return cues

    def save(self, body, note="导入 Markdown", force=False):
        cues = self.validate(body)
        bank.pin(self.root, self.catalog, {c.sound for c in cues if c.sound != "-"})
        if self.board:
            mix = merged(self.board, self.subs, cues, self.catalog)
            atomic(self.root / MERGE, mix)
        if force or not (self.current / SCORE).exists() or body != read_text(self.current / SCORE):
            if (self.current / SCORE).exists():
                old = {c.id: c for c in self.validate(read_text(self.current / SCORE))}
                differences = []
                for c in cues:
                    prior = old.pop(c.id, None)
                    if prior is None:
                        differences.append("新增 " + c.id)
                        continue
                    changes = [
                        f"{k} {a} → {b}"
                        for k, a, b in zip(columns(HEADER), columns(prior.row()), columns(c.row()))
                        if a != b
                    ]
                    if changes:
                        differences.append(c.id + " " + "、".join(changes))
                differences.extend("移除 " + k for k in old)
                if differences:
                    note += "　" + " / ".join(differences)
            revision = self.versions / f"v{int(self.version[1:]) + 1:04d}"
            revision.mkdir()
            if self.board:
                atomic(revision / MERGE, mix)
            atomic(revision / SCORE, body)
            self.log(note)
        if body != self.body:
            atomic(self.root / SCORE, body)
        self.body = body
        return cues

    def update_board(self, text):
        new = match_shots(text, self.subs)[2]
        old = match_shots(self.board, self.subs)[2]
        lines = [
            "# 新旧视频分镜差异",
            "",
            "原音效参数与已写的画面描述保留。请复核下列镜头，尤其是已有声音要求。",
            "",
        ]
        body = self.body
        for c in self.validate(body):

            def related(links, c=c):
                return [
                    (name, vis)
                    for name, refs, vis, _ in links.values()
                    if set(refs).intersection(c.refs.split(","))
                ]

            a, b = related(old), related(new)
            if a != b:
                lines.append(f"- {c.id}　{a} → {b}")
                c.shot = "、".join(k for k, v in b) or "-"
                body = patch_cue(body, c)
        atomic(self.root / "分镜变更.md", "\n".join(lines) + "\n")
        self.board = text
        atomic(self.hidden / "原分镜.md", text)
        self.save(body, "视频分镜更新 · 复核分镜变更.md", True)

    def edit(self, ident=None, shot=None, add=False, delta=0, **changes):
        cues = self.save(self.body, "保存手动修改")
        if add:
            if not ident or changes.get("at") is None or not changes.get("reason"):
                raise ValueError("补充画面事件需要 --id、--at 和 --why")
            c = Cue(ident, "-", shot or "-", "补充画面", 0, "-", -29, 0, 2, 40, "")
        else:
            matches = [
                c
                for c in cues
                if (ident and c.id == ident) or (not ident and shot and shot in c.shot.split("、"))
            ]
            if len(matches) != 1:
                raise ValueError(
                    "找不到唯一目标，请用 --id 指定。候选 " + " ".join(c.id for c in matches)
                )
            c = matches[0]
        for key, value in changes.items():
            if value is not None:
                setattr(c, key, value)
        c.db += delta
        self.save(patch_cue(self.body, c, add), "调整声音")
        return c.row()

    def restore(self, version):
        if not re.fullmatch(r"v\d{4,}", version):
            raise ValueError("版本号示例 v0001")
        path = self.versions / version / SCORE
        if not path.is_file():
            raise ValueError("找不到此版本")
        self.save(read_text(path), "恢复 " + version)
        return self.version

    def render(self, full=False, start=None, seconds=25):
        self.verify()
        cues = self.save(self.body, "保存手动修改")
        paths = bank.pin(self.root, self.catalog, {c.sound for c in cues if c.sound != "-"})
        if full:
            start, end = 0, self.duration
        else:
            if not 20 <= seconds <= 30:
                raise ValueError("样片时长应在 20 到 30 秒之间")
            length = min(round(seconds * 1000), self.duration)
            if start is None:
                start = choose_window(cues, self.duration, length, self.catalog)
            if start < 0 or start >= self.duration:
                raise ValueError("样片起点超出视频")
            start = min(start, self.duration - length)
            end = start + length
        folder = self.current / ("全片" if full else f"样片-{start}-{end}")
        wav = "独立音效.wav" if full else "样片音效.wav"
        mp4 = "完整预览.mp4" if full else "样片预览.mp4"
        with tempfile.TemporaryDirectory(dir=self.current) as tmp:
            stage = Path(tmp) / "export"
            stage.mkdir()
            peak = render_stem(cues, stage / wav, start, end, paths)
            got = mux(self.movie, stage / wav, stage / mp4, start, end, full)
            with (stage / wav).open("rb") as stream:
                hdr = stream.read(2048)
            pos = hdr.find(b"data")
            if (
                pos < 0
                or int.from_bytes(hdr[pos + 4 : pos + 8], "little") != (end - start) * RATE * 3
            ):
                raise ValueError("独立轨的采样数与时间表不符")
            lines = [
                "# 输出复核",
                "",
                f"{self.version}　原片 {stamp(start)} – {stamp(end)}",
                f"预览视频 {got / 1000:g} 秒。音效轨 48 kHz，单声道，24 位 PCM，{(end - start) * RATE} 个采样。",
                f"音效峰值 {peak:.1f} dBFS。" if peak > -150 else "区间全程留白。",
                "原声按原增益混入，最终限幅。请复听叠加处，人声被盖住时先降低或撤掉音效。",
                "",
                "| 编号 | 素材 | 原片起音 | 落点 | 结束 | 目标峰值 |",
                "|---|---|---|---|---|---|",
            ]
            warnings = []
            last_end = 0
            active = [c for c in cues if c.sound != "-"]
            for c in sorted(active, key=lambda cue: cue.at - self.catalog[cue.sound].mark):
                s = self.catalog[c.sound]
                a = c.at - s.mark
                tail = a + min(c.length or s.ms, s.ms)
                b = min(tail, self.duration)
                if a < end and b > start:
                    checks = []
                    if a < start:
                        checks.append("片头截去起音" if a < 0 else "样片从声音中途接入")
                    if tail > end:
                        checks.append("片尾截尾" if tail > self.duration else "尾音延续至样片外")
                    if max(a, start) < last_end:
                        checks.append("与前声重叠")
                    last_end = max(last_end, b)
                    if checks:
                        warnings.append(f"- {c.id}　" + "、".join(checks))
                    lines.append(
                        f"| {c.id} | {s.id} | {stamp(max(0, a))} | {stamp(c.at)} | {stamp(b)} | {c.db:g} dBFS |"
                    )
            if warnings:
                lines.extend(["", "## 边界与重叠复听", "", *warnings])
            atomic(stage / "复核.md", "\n".join(lines) + "\n")
            if folder.exists():
                folder = next(
                    folder.with_name(folder.name + f"-{i}")
                    for i in range(2, 9999)
                    if not folder.with_name(folder.name + f"-{i}").exists()
                )
            stage.rename(folder)
        self.log("生成 " + folder.name + "　" + stamp(start) + " – " + stamp(end))
        return folder / mp4, folder / wav


def choose_window(cues, duration, length, catalog):
    def rank(a):
        inside = [c for c in cues if a + 500 <= c.at < a + length - 500]
        cats = [catalog[c.sound].category for c in inside if c.sound != "-"]
        margin = sum(a + 1800 <= c.at < a + length - 1200 for c in inside if c.sound != "-")
        return 4 * len(set(cats)) + min(3, margin) + int(len(cats) < len(inside))

    return max([*range(0, duration - length, 1000), duration - length], key=rank)
