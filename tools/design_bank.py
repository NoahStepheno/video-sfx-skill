"""Generate our original offline sound library. Only the maintainer needs numpy/scipy."""

import csv
import wave
from pathlib import Path

import numpy as np
from scipy.signal import butter, sosfilt

OUT = Path(__file__).resolve().parents[1] / ".agents/skills/video-sfx/assets"
SR = 48000
rng = np.random.default_rng(1248)
rows = []


def noise(low, high):
    field = rng.normal(size=len(t))
    y = sosfilt(butter(2, [low, high], btype="band", fs=SR, output="sos"), field)
    return y / (np.std(y) + 1e-9)


def osc(freq):
    return np.sin(np.cumsum(freq + 0 * t) * 2 * np.pi / SR)


def attack(rate):
    return 1 - np.exp(-t / rate)


def piece(name, category, title, notes, seconds, peak, db, signal):
    global t
    t = np.arange(round(seconds * SR)) / SR
    y = signal()
    # Subtle, decorrelated early reflections. No sampled material.
    for delay, gain in [(0.018, 0.11), (0.036, 0.07), (0.071, 0.044), (0.107, 0.022)]:
        offset = int(delay * SR)
        y[offset:] += y[:-offset] * gain
    y *= np.minimum(t / 0.001, 1) * np.clip((seconds - t) / min(0.06, seconds / 6), 0, 1) ** 2
    y = (y * (27600 / np.max(np.abs(y)))).astype("<i2")
    with wave.open(str(OUT / "sounds" / (name + ".wav")), "wb") as f:
        f.setparams((1, 2, SR, 0, "NONE", "not compressed"))
        f.writeframes(y.tobytes())
    rows.append(
        [name, category, title, notes, round(seconds * 1000), peak, db, "原创合成 · CC0 1.0"]
    )


def air(sec, base, speed):
    env = np.sin(np.pi * t / sec) ** 0.8
    return env * (
        (0.59 + 0.2 * np.sin(speed * t)) * noise(base, base * 2.7)
        + 0.18 * noise(160, 470)
        + 0.10 * noise(450, 1200)
        + 0.65 * osc(base * 1.47 + 1.7 * np.sin(0.8 * t))
    )


def rise(p, bright):
    x = np.minimum(t / p, 1)
    env = (0.6 * x * x + 0.4 * x) * np.exp(-np.maximum(t - p, 0) * 13)
    return env * (
        0.42 * osc(80 + 100 * x * x)
        + 0.55 * noise(80, 300)
        + x * noise(270, 1080) * 0.45
        + bright * (x**4) * noise(1200, 6000)
    )


def impact(f, tail, hard):
    head = np.exp(-t * 70) * noise(190, 1600) * hard
    wood = np.exp(-t * 16) * noise(90, 300) * 0.26
    core = osc(f + f * 1.86 * np.exp(-t * 24)) + 0.23 * osc(2 * f + 50 * np.exp(-t * 14))
    return attack(0.002) * (core * np.exp(-t * tail) + head + wood)


def swipe(p, rate):
    env = np.exp(-(((t - p) * rate) ** 2))
    return env * (
        0.52 * noise(150, 520)
        + 0.25 * noise(500, 2000)
        + 0.17 * noise(2100, 4900) * np.cos(6 * t)
        + 0.18 * osc(350 - 240 * t)
    )


def key(f, p):
    return attack(0.0006) * (
        np.exp(-t * 62) * (0.56 * noise(210, 1800) + osc(f) + 0.3 * osc(1.63 * f))
        + 0.28 * np.exp(-np.abs(t - p) * 145) * noise(900, 3400)
    )


def card():
    # Two wood-like taps with a softer rebound, 37 ms apart.
    first = attack(0.0008) * np.exp(-t * 93) * (osc(680) + 0.32 * noise(600, 2900))
    echo = np.zeros_like(first)
    gap = round(0.037 * SR)
    echo[gap:] = first[:-gap] * 0.63
    return first + echo


def glide(p, base, span):
    x = np.clip(t / p, 0, 1)
    env = np.sin(x * np.pi / 2) ** 2 * np.exp(-np.maximum(t - p, 0) * 59)
    return env * (osc(base + span * x**2) * 0.48 + noise(base, base + span) * 0.31)


def candidates():
    # Append only. The original RNG sequence and identifiers must remain stable.
    piece("card", "点音", "双叩", "卡片 双脉冲 中轻", 0.116, 3, -25, card)
    piece(
        "snap",
        "点音",
        "干点击",
        "卡片 硬边 轻",
        0.082,
        2,
        -26,
        lambda: attack(0.0004) * np.exp(-t * 148) * (noise(950, 3900) + 0.73 * osc(780)),
    )
    piece(
        "pop",
        "点音",
        "软弹出",
        "气泡 圆润 中轻",
        0.140,
        6,
        -25,
        lambda: attack(0.002) * np.exp(-t * 42) * osc(410 + 510 * np.exp(-t * 112)),
    )
    piece(
        "dot",
        "点音",
        "细点",
        "小标记 明晰 轻",
        0.076,
        3,
        -28,
        lambda: attack(0.001) * np.exp(-t * 80) * (osc(1220) + 0.18 * osc(1940)),
    )
    piece("slide", "上滑", "轻滑", "图标 空气感 轻", 0.162, 92, -26, lambda: glide(0.092, 420, 590))
    piece(
        "sweep", "上滑", "低滑", "图标 柔和 中轻", 0.194, 114, -25, lambda: glide(0.114, 205, 310)
    )
    piece(
        "glint",
        "强调",
        "亮点",
        "前拍 明亮 中",
        0.224,
        8,
        -24,
        lambda: attack(0.003) * np.exp(-t * 24) * (osc(870) + 0.38 * osc(1610)),
    )
    piece("knock", "冲击", "短低击", "后拍 结论 中重", 0.310, 9, -23, lambda: impact(129, 18, 0.31))
    piece(
        "title",
        "冲击",
        "标题落印",
        "章节 切入 重",
        0.530,
        15,
        -22,
        lambda: impact(89, 10, 0.58) + 0.41 * np.exp(-t * 14) * osc(267),
    )
    piece(
        "rustle",
        "拟音",
        "薄纸擦动",
        "纸面 展开 轻",
        0.420,
        173,
        -27,
        lambda: (
            np.exp(-(((t - 0.173) * 10) ** 2)) * (0.66 + 0.34 * np.sin(t * 93)) * noise(680, 6400)
        ),
    )


if __name__ == "__main__":
    (OUT / "sounds").mkdir(parents=True, exist_ok=True)
    piece("mist", "氛围", "远处低鸣", "悬念 预警 深沉", 4.8, 2300, -33, lambda: air(4.8, 47, 0.88))
    piece("haze", "氛围", "空房回声", "思考 空间 中性", 3.6, 1800, -35, lambda: air(3.6, 94, 1.5))
    piece("drift", "氛围", "暖风", "回忆 柔和", 5.2, 2450, -34, lambda: air(5.2, 128, 1.1))
    piece("lift", "渐强", "微光上行", "增长 期待 轻", 1.4, 1200, -25, lambda: rise(1.2, 0.18))
    piece("draw", "渐强", "深呼吸", "悬念 揭晓 克制", 2.15, 1870, -28, lambda: rise(1.87, 0.07))
    piece("flash", "渐强", "快速抬升", "快速增长 数字", 0.85, 650, -27, lambda: rise(0.65, 0.26))
    piece(
        "felt", "冲击", "毛毡轻落", "肯定 观点 柔和", 0.59, 16, -26, lambda: impact(113, 10, 0.09)
    )
    piece("depth", "冲击", "低频落点", "揭晓 沉稳", 1.12, 22, -27, lambda: impact(60, 5, 0.14))
    piece("stone", "冲击", "石面短击", "警醒 强调", 0.45, 9, -27, lambda: impact(152, 13, 0.56))
    piece("silk", "过渡", "丝绸掠过", "滑动 柔和", 0.61, 264, -29, lambda: swipe(0.264, 9))
    piece("arc", "过渡", "空间推进", "推镜 进入", 1.15, 625, -28, lambda: swipe(0.625, 5.4))
    piece("cut", "过渡", "快速划过", "切换 轻", 0.34, 130, -27, lambda: swipe(0.13, 16))
    piece("press", "拟音", "按键", "敲击 点击", 0.21, 4, -28, lambda: key(419, 0.052))
    piece("tick", "拟音", "表针", "等待 时间", 0.22, 3, -31, lambda: key(980, 0.022))
    piece(
        "paper",
        "拟音",
        "纸张翻动",
        "翻页 文档",
        0.74,
        335,
        -28,
        lambda: (
            swipe(0.335, 7) * (0.5 + 0.41 * np.sin(t * 61))
            + 0.18 * np.exp(-(((t - 0.26) * 12) ** 2)) * noise(2300, 8100)
        ),
    )
    candidates()
    with (OUT / "library.csv").open("w", encoding="utf-8", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows(
            [["id", "类别", "名称", "意图", "时长ms", "落点ms", "峰值dBFS", "来源"], *rows]
        )
