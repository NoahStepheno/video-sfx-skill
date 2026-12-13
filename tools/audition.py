"""Reproduce the 小店的一本账 comparisons in a fresh directory, without touching the baseline."""

import argparse
import random
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".agents/skills/video-sfx/scripts"))

import bank
import media
from project import SCORE, Project, create
from story import Cue, patch_cue, read_text


def change(p, body, ident, **values):
    cue = next(c for c in p.validate(body) if c.id == ident)
    for name, value in values.items():
        setattr(cue, name, value)
    return patch_cue(body, cue)


def baseline(p, source):
    path = source / "制作/版本/v0003" / SCORE
    if path.is_file():
        return read_text(path), "v0003"
    body = p.body
    for c in p.validate(body):
        c.sound = "-"
        c.reason = "重建版保留原声。"
        body = patch_cue(body, c)
    body = change(p, body, "C0005", refs="4,5", at=13542, sound="lift", db=-25, reason="末柱停稳")
    body = change(
        p,
        body,
        "C0007",
        at=22100,
        sound="mist",
        db=-35,
        length=4800,
        fade_out=180,
        reason="问句铺底",
    )
    return change(p, body, "C0011", at=43542, sound="flash", db=-30, reason="回看增长"), "重建版"


def stem_peak(p, body):
    cues = p.validate(body)
    paths = bank.pin(p.root, p.catalog, {c.sound for c in cues if c.sound != "-"})
    with tempfile.TemporaryDirectory() as folder:
        return media.render_stem(cues, Path(folder) / "stem.wav", 12000, 16000, paths)


def growth(p, body):
    for i, (at, visual) in enumerate(
        [(12417, "首柱出现"), (12750, "显示 ×2.0"), (13417, "首次显示 ×3.0")], 1
    ):
        ref = "4" if i < 3 else "5"
        cue = Cue(
            f"G{i}",
            ref,
            ref.zfill(3),
            visual,
            at,
            "tick",
            -23,
            120,
            2,
            25,
            "增长组辅助点音，只提示可辨认的阶段。",
        )
        body = patch_cue(body, cue, True)
    return change(
        p,
        body,
        "C0006",
        sound="stone",
        db=-18,
        length=240,
        reason="反转重音落在 ¥0，缩尾给「可账上」留空间，待复听。",
    )


def window(path, start=0, length=25):
    return media.run("ffmpeg", "-ss", start, "-i", path, "-t", length, "-f", "s24le", "pipe:1")


def blind(out, clips):
    order = list(clips)
    random.SystemRandom().shuffle(order)
    for name, keys, start, end in [("初听", order, 0, 25), ("复听", order[::-1], 7, 11)]:
        graph = ""
        for i in range(len(keys)):
            graph += (
                f"[{i}:v]trim=start={start}:end={end},setpts=PTS-STARTPTS[v{i}];"
                f"[{i}:a]atrim=start={start}:end={end},asetpts=N/SR/TB[a{i}];"
            )
        graph += "".join(f"[v{i}][a{i}]" for i in range(len(keys)))
        graph += f"concat=n={len(keys)}:v=1:a=1[v][a]"
        media.run(
            "ffmpeg",
            *(item for k in keys for item in ("-i", clips[k])),
            "-filter_complex",
            graph,
            "-map",
            "[v]",
            "-map",
            "[a]",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            17,
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            out / (name + ".mp4"),
        )
    media.atomic(
        out / "听后揭晓.txt",
        "初听每版 25 秒　"
        + " / ".join(order)
        + "\n复听每版 4 秒　"
        + " / ".join(order[::-1])
        + "\n",
    )


def first_round(p, source):
    out = p.root.parent
    a, origin = baseline(p, source)
    b = change(p, a, "C0005", db=-16)
    c = growth(p, b)
    correction = stem_peak(p, b) - stem_peak(p, c)
    for cue in p.validate(c):
        if cue.sound != "-" and 12000 <= cue.at < 16000:
            c = change(p, c, cue.id, db=cue.db + correction)
    clips = {}
    lines = [
        "# 编排试听 · 小店的一本账",
        "",
        "先看初听，每版 25 秒，固定播放音量。再看复听，每版 4 秒，顺序反转。听后揭晓.txt 记录顺序。",
        "记录设备、自然注意到的重点、翻了三倍和可账上是否清楚、是否只觉得更响。",
        "",
        f"原片 5–30 秒。A 沿用{origin}，B 仅首次渐强 +9 dB。C 加三个 tick 和一次 stone，12–16 秒统一校正 {correction:+.4f} dB。原声处理一致。",
        "",
        "| 版本 | 12–16 秒独立轨峰值 | 分镜 | 样片 |",
        "|---|---|---|---|",
    ]
    for key, body in zip("ABC", [a, b, c]):
        p.save(body, key + " · 待听")
        video, stem = p.render(start=5000)
        clips[key] = video
        data = window(stem)
        peak = media.peak_db(media.wavclip(stem)[7 * media.SR : 11 * media.SR])
        if key == "A":
            reference = data
            old = source / "制作/版本/v0003/全片/独立音效.wav"
            if old.exists() and reference != window(old, 5):
                raise ValueError("A 与原基线独立轨不同")
        elif (
            data[: 7 * 144000] != reference[: 7 * 144000]
            or data[11 * 144000 :] != reference[11 * 144000 :]
        ):
            raise ValueError("实验窗外音效改变")
        if key == "B":
            target = peak
        if key == "C" and abs(peak - target) > 0.001:
            raise ValueError("独立轨峰值未对齐")
        lines.append(
            f"| {key} | {peak:.4f} dBFS | [分镜]({(p.current / SCORE).relative_to(out)}) | [混音]({video.relative_to(out)}) |"
        )
    blind(out, clips)
    lines.extend(
        [
            "",
            "独立轨与复核报告在各混音同目录。窗外 PCM 一致。",
            "",
            "听者、设备、顺序、重点、遮字与疲劳待记录。结论待试听，保留 A。",
        ]
    )
    media.atomic(out / "试听记录.md", "\n".join(lines) + "\n")
    print("\n".join(lines))


def new_round(source, folder):
    folder.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as empty:
        return create(
            source / "原片.mp4",
            source / "口播.srt",
            folder / "制作",
            source / "视频分镜.md",
            library=empty,
            style="tech",
        )


SHORT_SOUNDS = ("card", "snap", "pop", "dot", "slide", "sweep")


def screen_tones(p):
    """Four real-time hits per short sound, followed by a pair and two single gestures."""
    cues = []
    for i, key in enumerate(SHORT_SOUNDS):
        for j, offset in enumerate((250, 780, 1230, 1620)):
            cues.append(
                Cue(
                    f"T{i}-{j}",
                    "-",
                    "-",
                    "四次入场",
                    2000 * i + offset,
                    key,
                    -25,
                    0,
                    2,
                    25,
                    "复听疲劳",
                )
            )
    for key, at in [("glint", 12250), ("knock", 13050), ("title", 14250), ("rustle", 15250)]:
        cues.append(
            Cue(key, "-", "-", "单独试听", at, key, p.catalog[key].db, 0, 2, 40, "复核音色")
        )
    paths = bank.pin(p.root, p.catalog, {c.sound for c in cues})
    media.render_stem(cues, p.root.parent / "连续点音与轻重配对.wav", 0, 16000, paths)
    return (
        "[16 秒单听](连续点音与轻重配对.wav)　前 12 秒依次为 "
        + "、".join(SHORT_SOUNDS)
        + "，每种两秒内响四次，首尾相距 1.37 秒，目标峰值 −25 dBFS。末四秒依次为 glint、knock、title、rustle，使用素材建议峰值。"
    )


def more_rounds(source, out, c):
    p = new_round(source, out / "02-三笔账")
    lines = [
        "# 三笔账 · 原片 20–45 秒与全片",
        "",
        "以 C 为实验底稿。回看时只留 ×2.0 点音，复用 lift 渐强。片尾反问不加音效。",
        "同一 tick 分别提示首笔或全部三笔，无纸声。比较第三次是否疲劳、回看能否认出、结尾是否干净。",
        "",
    ]
    body = change(
        p, c, "C0011", sound="lift", db=-25, reason="复用首次渐强到末柱，回看仅留一次辅助点音。"
    )
    body = patch_cue(
        body,
        Cue(
            "R1",
            "11",
            "011",
            "再次显示 ×2.0",
            42750,
            "tick",
            -27,
            120,
            2,
            25,
            "回看同一增长过程，缩减为一个中间点。",
        ),
        True,
    )
    for count, title in [(1, "只提示首笔"), (3, "提示三笔")]:
        for i in range(count):
            body = change(
                p,
                body,
                f"C{i + 8:04}",
                sound="tick",
                db=-25,
                length=120,
                fade_out=25,
                reason=f"账目组第 {i + 1} 笔，提示{'列举入口' if count == 1 else '同类卡片入场'}，静态文字不加纸声。",
            )
        p.save(body, title + " · 待听")
        clip, stem = p.render(start=20000)
        full, track = p.render(full=True)
        if window(track, 20) != window(stem):
            raise ValueError("三笔账样片与全片不一致")
        lines.append(
            f"- {p.version}　{title}　[样片]({clip.relative_to(p.root.parent)})　[全片]({full.relative_to(p.root.parent)})"
        )
    lines.extend(["", "样片与全片相应独立轨逐采样一致。听者、设备、顺序和偏好待记录，未采纳。"])
    media.atomic(p.root.parent / "试听记录.md", "\n".join(lines) + "\n")

    p = new_round(source, out / "03-换声")
    lines = [
        "# 音色替换 · 原片 5–30 秒",
        "",
        screen_tones(p),
        "",
        "在待验证的 C 上固定三个落点、各点峰值与渐入渐出，按素材落点倒推起音，使用自然全长。",
        "最后一版只把 sweep 的第二次点音降 3 dB。逐对比较，检查抢字、尖刺、尾音和小音量辨识度。",
        "",
    ]
    for key in SHORT_SOUNDS:
        body = c
        for ident in ("G1", "G2", "G3"):
            body = change(p, body, ident, sound=key, length=0)
        p.save(body, "固定落点换声 · " + key)
        clip, _ = p.render(start=5000)
        lines.append(f"- {p.version}　[{key}]({clip.relative_to(p.root.parent)})")
    p.edit("G2", delta=-3)
    clip, _ = p.render(start=5000)
    lines += [
        f"- {p.version}　[只降第二点]({clip.relative_to(p.root.parent)})",
        "",
        "听者、设备、顺序、遮字、重复疲劳待记录。候选仅用于筛选，未采纳。",
    ]
    media.atomic(p.root.parent / "试听记录.md", "\n".join(lines) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "dist/示例")
    parser.add_argument("--out", type=Path, default=ROOT / "dist/音效验证")
    parser.add_argument("--more", action="store_true", help="从已生成的 C 继续三笔账和换声对照")
    args = parser.parse_args()
    source = args.source.resolve()
    out = args.out.resolve()
    folder = out / "01-编排"
    if args.more:
        project = Project(folder / "制作")
        more_rounds(source, out, read_text(project.versions / "v0004" / SCORE))
    else:
        first_round(new_round(source, folder), source)
