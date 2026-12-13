"""Local timing fixture. Requires macOS say, Pillow and the system FFmpeg. Not bundled."""

import os
import subprocess as sp
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

root = Path(__file__).resolve().parents[1] / ".build" / "示范原片"
root.mkdir(exist_ok=True, parents=True)
os.chdir(root)
scenes = [
    (0, 4.8, "如果订单暴涨，生意就一定更好吗？", "一个问题", "订单增长", "一定是好事吗？"),
    (5, 9.5, "去年十一月，一家小店试着做了一次大促。", "01   起点", "十一月", "第一次尝试促销"),
    (10, 12, "那个月，", "02   销量", "订单量", "一切都很顺利"),
    (12, 13, "订单量", "02   销量", "× 1.0", "订单量"),
    (13, 14.4, "翻了三倍。", "02   销量", "× 3.0", "订单量"),
    (15, 19, "可账上，一分钱都没多。", "03   转折", "¥ 0", "账面新增现金"),
    (20, 24.5, "钱到底去了哪里？我们把账单拆开看。", "04   问题", "钱去哪了？", "从一笔订单说起"),
    (25, 29.5, "第一，售价打了折，利润先少了一半。", "05   折扣", "- 50%", "每单利润"),
    (30, 34.5, "第二，发货越多，包装和运费也越高。", "06   支出", "包装与运费", "每单多一笔成本"),
    (35, 39.5, "还有一笔钱，压在了新买的库存里。", "07   备货", "库存", "现金留在货架上"),
    (40, 44.5, "再看一次，订单量翻了三倍。", "08   复盘", "× 3.0", "订单量"),
    (45, 49.5, "但每一单留下来的钱，都变少了。", "09   反差", "每单结余", "还要减去额外支出"),
    (
        50,
        54.5,
        "真正值得看的，是每笔订单的净收入。",
        "10   结论",
        "净收入",
        "扣掉成本后，还剩多少？",
    ),
    (55, 59.4, "如果是你，下次还会继续打折吗？", "11   留白", "再想一想", "下一次促销"),
]


def stamp(t):
    return f"00:00:{int(t):02d},{round(1000 * (t - int(t))):03d}"


Path("口播.srt").write_text(
    "\n\n".join(
        f"{i + 1}\n{stamp(a)} --> {stamp(b)}\n{s}" for i, (a, b, s, *_) in enumerate(scenes)
    )
    + "\n"
)
Path("视频分镜.md").write_text(
    "# 小店的一本账\n\n| 镜号 | 台词 | 画面 |\n|---|---|---|\n"
    + "".join(
        f"| {i + 1:03d} | {s} | {label} {title} |\n"
        for i, (_, _, s, label, title, _) in enumerate(scenes)
    )
)
raw = bytearray(60 * 48000 * 2)
for i, (a, b, s, *_) in enumerate(scenes):
    sp.run(["say", "-v", "Tingting", "-r", "195", "-o", "tmp.aiff", s], check=True)
    data = sp.check_output(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-i",
            "tmp.aiff",
            "-ar",
            "48000",
            "-ac",
            "1",
            "-f",
            "s16le",
            "-",
        ]
    )
    speed = max(1, len(data) / 96000 / (b - a - 0.08))
    if speed > 1:
        data = sp.check_output(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-i",
                "tmp.aiff",
                "-af",
                f"atempo={speed:.3f}",
                "-ar",
                "48000",
                "-ac",
                "1",
                "-f",
                "s16le",
                "-",
            ]
        )
    raw[round(a * 96000) : round(a * 96000) + len(data)] = data
Path("speech.pcm").write_bytes(raw)
cmd = [
    "ffmpeg",
    "-loglevel",
    "error",
    "-y",
    "-f",
    "rawvideo",
    "-pix_fmt",
    "rgb24",
    "-s",
    "960x540",
    "-r",
    "24",
    "-i",
    "-",
    "-f",
    "s16le",
    "-ar",
    "48000",
    "-ac",
    "1",
    "-i",
    "speech.pcm",
    "-c:v",
    "libx264",
    "-threads",
    "4",
    "-pix_fmt",
    "yuv420p",
    "-crf",
    "18",
    "-preset",
    "veryfast",
    "-af",
    "volume=-2dB",
    "-c:a",
    "aac",
    "原片.mp4",
]
p = sp.Popen(cmd, stdin=sp.PIPE)
font = lambda size: ImageFont.truetype("/System/Library/Fonts/Hiragino Sans GB.ttc", size, index=1)
f1, f2, f3, f4 = map(font, [21, 86, 29, 17])
for i in range(60 * 24):
    t = i / 24
    a, b, s, label, title, cap = next(x for x in reversed(scenes) if t >= x[0])
    im = Image.new("RGB", (960, 540), "#101D25")
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((54, 48, 64, 58), 4, fill="#8CE9C5")
    d.text((79, 53), "小店的一本账    /    " + label, font=f1, fill="#aebdc6", anchor="lm")
    d.text(
        (903, 53), f"VOICE   +   SFX       {int(t):02d} / 60", anchor="rm", font=f4, fill="#8CE9C5"
    )
    d.line((54, 88, 906, 88), fill="#31414B")
    if 12 <= t < 15 or 40 <= t < 45:
        x = min(1, max(0, (t - (12.4 if t < 15 else 42.4)) / 1.2))
        title = f"× {3 - 2 * (1 - x) ** 2:.1f}"
        for j in range(12):
            top = 323 - (20 + 10 * j) * min(1, max(0, x * 13 - j))
            d.rounded_rectangle(
                (555 + j * 28, top, 571 + j * 28, 325), 4, fill="#8CE9C5" if j == 11 else "#36665E"
            )
    d.text((52, 223), title, anchor="lm", font=f2, fill="#f5f0df")
    d.text((57, 320), cap, anchor="lm", font=f3, fill="#8CE9C5")
    if t < b:
        d.text((480, 440), s, anchor="mm", font=f3, fill="#F8FBFB")
    d.line((54, 497, 906, 497), width=3, fill="#344A53")
    d.line((54, 497, 54 + 852 * t / 60, 497), width=3, fill="#8CE9C5")
    p.stdin.write(im.tobytes())
p.stdin.close()
assert p.wait() == 0
Path("speech.pcm").unlink()
Path("tmp.aiff").unlink()
