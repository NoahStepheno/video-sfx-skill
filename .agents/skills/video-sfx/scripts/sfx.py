"""Video SFX 0.1 · offline production entry point."""

import argparse
import csv
import os
import sys
import tempfile
from pathlib import Path

import bank
from media import atomic, binary, frames, probe, run, video_input, wavclip
from project import MERGE, SCORE, Project, asset, create
from story import STYLES, moment, plain, read_text, stamp


def doctor(folder=None):
    if sys.version_info < (3, 9):  # noqa: UP036 - direct source installations
        raise ValueError("源码版需要 Python 3.9 或更高版本。")
    result = []
    for name in ("ffmpeg", "ffprobe"):
        version = run(name, "-version").decode(errors="replace").splitlines()[0]
        result.append(version + "　" + binary(name))
    sounds = bank.builtins()
    with tempfile.TemporaryDirectory(dir=folder) as d:
        wav = Path(d) / "环境检查.wav"
        src = sounds["lift"].path
        if not wavclip(src):
            raise ValueError("音效解码失败")
        pcm = run("ffmpeg", "-i", src, "-t", "0.1", "-f", "s16le", "pipe:1")
        if len(pcm) != 9600:
            raise ValueError("PCM 转换长度有误")
        run("ffmpeg", "-i", src, "-t", "0.05", "-c:a", "pcm_s24le", wav)
        if not probe(wav)[2]:
            raise ValueError("音频写入失败")
    return "\n".join(
        [
            *result,
            f"自检通过 · Python {sys.version.split()[0]} · 内置 {len(sounds)} 个声音 · 读写与 PCM 转换正常",
        ]
    )


def align(p, ident, word, model):
    os.environ["HF_HUB_OFFLINE"] = "1"
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return "当前环境未含可选语音模型。保留 SRT 时间，配合 inspect 听原声。"
    p.verify()
    cue = next((c for c in p.validate(p.body) if c.id == ident), None)
    if not cue or not plain(word):
        raise ValueError("请指定有效编号及要定位的词。")
    ss = [s for s in p.subs if s.id in cue.refs.split(",")]
    if not ss:
        raise ValueError("此声音未关联字幕。")
    start = max(0, ss[0].start + p.offset - 1400)
    end = min(p.duration, ss[-1].end + p.offset + 1300, start + 30000)
    try:
        model = WhisperModel(model, device="cpu", compute_type="int8", local_files_only=True)
    except (OSError, ValueError, RuntimeError) as exc:
        return f"无法载入本机缓存，保留 SRT。{exc}"
    with tempfile.TemporaryDirectory() as d:
        file = Path(d) / "word.wav"
        run(
            "ffmpeg",
            *video_input(p.movie),
            "-vn",
            "-af",
            f"aresample=16000:async=1:first_pts=0,atrim=start={start / 1000}:end={end / 1000},asetpts=N/SR/TB",
            "-ac",
            "1",
            file,
        )
        parts, _ = model.transcribe(str(file), word_timestamps=True, language="zh", beam_size=3)
        units = [w for part in parts for w in part.words]
    seq = "".join(plain(w.word) for w in units)
    positions = [w for w in units for _ in plain(w.word)]
    at = seq.find(plain(word))
    report = [f"原片区间 {stamp(start)} – {stamp(end)} · 模型候选仅供复听"]
    if at < 0:
        report.append("没有可靠匹配，保留原字幕。")
    while at >= 0:
        left = positions[at]
        right = positions[at + len(plain(word)) - 1]
        report.append(
            f"{word}　{stamp(start + round(1000 * left.start))} – {stamp(start + round(1000 * right.end))}"
        )
        at = seq.find(plain(word), at + 1)
    report.extend(
        f"{stamp(start + round(1000 * w.start))}　{w.word}　{w.probability:.2f}" for w in units
    )
    atomic(p.root / "核对" / (ident + "-词时间.txt"), "\n".join(report))
    return "\n".join(report)


def main():
    parser = argparse.ArgumentParser(description="Video SFX · 口播音效制作")
    commands = parser.add_subparsers(dest="cmd")

    def command(name, desc, project=True):
        c = commands.add_parser(name, help=desc)
        if project:
            c.add_argument("project", type=Path)
        return c

    c = command("doctor", "自检与输出目录探测", False)
    c.add_argument("--out")
    c = command("studio", "启动本地制作台", False)
    c.add_argument("--no-browser", action="store_true")
    c = command("library", "查看或配置本地素材库", False)
    c.add_argument("--set", metavar="DIR")
    c.add_argument("--clear", action="store_true")
    c.add_argument("--query", default="")
    c.add_argument("--project")
    c = command("plan", "读取 MP4、SRT 和可选的 Markdown 分镜", False)
    c.add_argument("mp4")
    c.add_argument("srt")
    c.add_argument("--board")
    c.add_argument("--style", choices=STYLES, help="新项目默认 restrained，tech 为科技口播实验")
    c.add_argument("--actions", help="科技口播已核对的动作 CSV，原片绝对时间")
    c.add_argument("--out")
    c.add_argument("--library")
    c.add_argument("--offset-ms", type=int, default=0)
    c = command("listen", "试听一个素材")
    c.add_argument("sound")
    c = command("inspect", "查看原片帧和原声音频")
    c.add_argument("--start", type=moment, required=True)
    c.add_argument("--seconds", type=float, default=4)
    c.add_argument("--fps", type=float, default=4)
    c = command("align", "本地语音模型辅助定位")
    c.add_argument("--id", required=True)
    c.add_argument("--word", required=True)
    c.add_argument("--model", default="small")
    c = command("import", "校验并导入本项目 Markdown 音效方案")
    c.add_argument("score")
    command("check", "校验当前音效分镜，保存手动修改")
    c = command("edit", "局部调整，或增加无对白画面音效")
    c.add_argument("--id")
    c.add_argument("--shot")
    c.add_argument("--add", action="store_true")
    c.add_argument("--at", type=moment)
    c.add_argument("--sound")
    c.add_argument("--db", type=float)
    c.add_argument("--delta", type=float, default=0)
    c.add_argument("--why")
    c.add_argument("--visual")
    c.add_argument("--refs")
    c.add_argument("--length-ms", type=int)
    c.add_argument("--fade-in", type=int)
    c.add_argument("--fade-out", type=int)
    c = command("note", "记录已确认、跳过的步骤或其他决定")
    c.add_argument("note")
    c = command("restore", "从旧版分镜恢复，保留已有版本")
    c.add_argument("version")
    c = command("sample", "制作样片视频和独立样片音效")
    c.add_argument("--start", type=moment)
    c.add_argument("--seconds", type=float, default=25)
    command("full", "制作全长独立轨和混音预览")
    opts = parser.parse_args()
    cmd = opts.cmd
    if cmd in (None, "studio"):
        import studio

        studio.serve(getattr(opts, "no_browser", False))
    elif cmd == "doctor":
        print(doctor(opts.out))
    elif cmd == "library":
        if opts.clear:
            bank.CONFIG.unlink(missing_ok=True)
        if opts.set:
            if not Path(opts.set).expanduser().is_dir():
                raise ValueError("请指定个人素材目录")
            bank.CONFIG.parent.mkdir(exist_ok=True, parents=True)
            atomic(bank.CONFIG, str(Path(opts.set).expanduser().resolve()))
        if opts.project:
            p = Project(opts.project)
            if bank.library_path():
                print(p.refresh(bank.library_path()))
            sounds = p.catalog
        else:
            sounds = bank.builtins()
            extra, errors = bank.personal()
            sounds.update(extra)
            for msg in errors:
                print(msg)
        for k, v in sounds.items():
            line = (
                f"{k}　{v.category} · {v.title}　{v.notes}　{v.ms}ms　落点 {v.mark}ms　{v.db:g}dBFS"
            )
            if opts.query.casefold() in line.casefold():
                print(line)
    elif cmd == "plan":
        p = create(
            opts.mp4,
            opts.srt,
            opts.out,
            opts.board,
            opts.offset_ms,
            opts.library,
            opts.style,
            opts.actions,
        )
        print(STYLES[p.style], p.version, p.root / SCORE)
        if p.board:
            print(p.root / MERGE)
        print(read_text(p.root / "核对/校时.md"))
    else:
        p = Project(opts.project)
        if cmd == "listen":
            print(p.listen(opts.sound))
        elif cmd == "inspect":
            p.verify()
            dest = p.root / "核对" / f"片段-{opts.start}-{opts.seconds:g}-{opts.fps:g}"
            n = frames(p.movie, dest, opts.start / 1000, opts.seconds, opts.fps)
            print(n, "帧，时间表与原声见", dest)
        elif cmd == "align":
            print(align(p, opts.id, opts.word, opts.model))
        elif cmd == "import":
            p.verify()
            p.save(read_text(asset(opts.score, ".md")).replace("\r\n", "\n"))
            print(p.version, p.root / SCORE)
        elif cmd == "check":
            p.verify()
            cues = p.save(p.body, "保存手动修改")
            print(p.version, len(cues), "条记录，", sum(c.sound != "-" for c in cues), "个声音")
        elif cmd == "edit":
            print(
                p.edit(
                    opts.id,
                    opts.shot,
                    opts.add,
                    opts.delta,
                    at=opts.at,
                    sound=opts.sound,
                    db=opts.db,
                    reason=opts.why,
                    visual=opts.visual,
                    refs=opts.refs,
                    length=opts.length_ms,
                    fade_in=opts.fade_in,
                    fade_out=opts.fade_out,
                )
            )
            print(p.version, p.root / SCORE)
        elif cmd == "note":
            p.save(p.body, "保存手动修改")
            p.log(opts.note)
            print(p.version, p.root / "制作记录.md")
        elif cmd == "restore":
            print(p.restore(opts.version), p.root / SCORE)
        elif cmd in ("sample", "full"):
            print(
                *p.render(
                    cmd == "full", getattr(opts, "start", None), getattr(opts, "seconds", 25)
                ),
                sep="\n",
            )


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if stream is not None:
            stream.reconfigure(encoding="utf-8")
    try:
        main()
    except (ValueError, OSError, csv.Error, RuntimeError) as exc:
        if sys.stderr:
            print("制作未完成 · " + str(exc), file=sys.stderr)
        raise SystemExit(1)
