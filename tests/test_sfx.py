"""Regression suite with real FFmpeg inputs. No internet, speech model, or personal audio required."""

import http.client
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / ".agents/skills/video-sfx/scripts"
sys.path.insert(0, str(SCRIPTS))

import bank
import media
import story
from project import MERGE, Project, create

SUB = """1
00:00:00,200 --> 00:00:01,800
开头 | A & B

2
00:00:12,000 --> 00:00:13,000
订单量

3
00:00:13,000 --> 00:00:14,400
翻了三倍。

4
00:00:25,000 --> 00:00:28,000
再看一次，订单量翻了三倍。
"""

BOARD = """# 试剪

| 镜号 | 台词 | 画面 | 原音效 |
|---|---|---|---|
| 03A | 翻了三倍。 | 柱顶 | 静音 |
| 001 | 开头 &#124; A &amp; B | 提问 | |
| 002 | 订单量 | 起点 | |
| 004 | 再看一次，订单量翻了三倍。 | 复盘 | |
| 006 | 后来剪掉的内容 | 已删除 | |
"""


def pcm(path):
    data = path.read_bytes()
    return data[data.index(b"data") + 8 :]


class StoryTests(unittest.TestCase):
    def test_independent_taps_allow_exactly_1200ms(self):
        rows = [
            "A,-,-,切到全景,1,点音,-,cut,切镜",
            "B,-,-,图标,2.199,点音,-,dot,过近",
            "C,-,-,切回人物,2.200,点音,-,cut,恰好达标",
            "D,-,-,按键,3.401,点音,-,press,稍晚",
            "E,-,-,同帧,3.401,点音,-,dot,避免重复",
            "F,-,-,标题,7.201,重音,-,title,保留重音",
            "G,-,-,切至远景,8.401,点音,-,cut,保护重音",
        ]
        table = "\n".join([",".join(story.ACTION_HEADER), *rows])
        cues = story.reviewed_actions(table, bank.builtins())
        self.assertEqual([c.id for c in cues if c.sound != "-"], list("ACDF"))
        self.assertIn("1.2", cues[1].reason)
        self.assertIn("3.8", cues[-1].reason)

    def test_cut_proposals_use_visual_evidence_and_tap_spacing(self):
        subs = [
            story.Sub(str(i), t, t + 700, text)
            for i, (t, text) in enumerate(
                [
                    (500, "看看窗外"),
                    (1699, "路上有人"),
                    (1700, "回到店内"),
                    (3000, "继续聊聊"),
                    (4500, "这里不变"),
                    (6000, "口播说切镜"),
                    (7500, "拿起手机"),
                ]
            )
        ]
        board = """| 镜号 | 台词 | 画面 |
|---|---|---|
| 1 | 看看窗外 | 普通切镜 |
| 2 | 路上有人 | 硬切街道 |
| 3 | 回到店内继续聊聊 | 镜头切换到室内 |
| 4 | 这里不变 | 不切换镜头 |
| 5 | 拿起手机 | 切回手部 |
"""
        analysis = ([], [-3.0] * 74 + [-1.0] * 4, {6000: 80})
        args = (subs, board, 9000, bank.builtins(), 0, analysis)
        cues = story.design(*args)
        self.assertEqual(
            [(c.at, c.sound) for c in cues if c.sound != "-"],
            [(500, "cut"), (1700, "cut")],
        )
        self.assertIn("1.2", cues[1].reason)
        self.assertIn("强峰值", cues[-1].reason)
        self.assertTrue(all(c.sound == "-" for c in story.design(*args, style="tech")))

    def test_caption_accent_wins_over_nearby_independent_taps(self):
        catalog = bank.builtins()
        table = (SCRIPTS.parent / "references/caption-actions.csv").read_text(
            encoding="utf8"
        )
        header, first, second, third = table.splitlines()
        for n in (0, 1, 2):
            taps = [first, second]
            for i in range(n):
                taps[i] = taps[i].replace("点音", "留白")
            # File order must not determine the winner.
            rows = "\n".join([header, third, *taps])
            cues = story.reviewed_actions(rows, catalog)
            self.assertEqual([c.at for c in cues], [4800, 5600, 6933])
            self.assertEqual([c.sound for c in cues], ["-", "-", "knock"])
            for cue in cues[n:2]:
                self.assertIn("T3", cue.reason)
                self.assertIn(story.stamp(6933), cue.reason)
            self.assertEqual(cues[-1].db, catalog["knock"].db)
        no_accent = table.replace("重音", "待核")
        for rows in [no_accent, table + "K,-,-,自带强调,6.933,已有,-,-,原声有提示\n"]:
            cues = story.reviewed_actions(rows, catalog)
            self.assertEqual([c.id for c in cues if c.sound != "-"], ["T1"])

    def test_caption_priority_boundaries_and_groups(self):
        rows = [
            "A,-,-,第一条,1,点音,-,dot,与重音间隔正好达标",
            "B,-,-,结果,4.800,重音,-,knock,强调结果",
            "C,-,-,提示,9,点音,-,dot,与重音同帧",
            "D,-,-,结论,9,重音,-,felt,同帧只留一声",
            "E,-,-,提示,13,点音,-,dot,独立提示",
            "F,-,-,卡片,17,点音,卡,card,连续动作",
            "G,-,-,末张,17.2,重音,卡,knock,收束",
            "H,-,-,下段,17.5,重音,-,title,不能打断收束",
            "I,-,-,提示,22,点音,-,dot,下一动作距此不足间隔",
            "J,-,-,普通字幕,23,留白,-,-,保留原声",
            "K,-,-,标题,25.799,重音,-,felt,最后强调",
            "L,-,-,提示,30,点音,-,dot,不跨过动作组预留",
            "M,-,-,第一项,31,点音,步骤,card,分组边界",
            "N,-,-,下一段,32,重音,-,title,与前组分开审查",
        ]
        table = "\n".join([",".join(story.ACTION_HEADER), *rows])
        cues = story.reviewed_actions(table, bank.builtins())
        self.assertEqual([c.id for c in cues if c.sound != "-"], list("ABDEFGKL"))
        self.assertIn("G", cues[7].reason)
        self.assertIn(story.stamp(17200), cues[7].reason)

    def test_recorded_foley_marks_and_rules(self):
        import wave

        catalog = bank.builtins()
        assets = SCRIPTS.parent / "assets"
        files = {p.stem for p in (assets / "sounds").glob("fx-*.wav")}
        self.assertEqual(files, {key for key in catalog if key.startswith("fx-")})
        self.assertEqual(len(files), 24)
        self.assertNotEqual(catalog["paper"].sha, catalog["fx-paper"].sha)
        for key in files:
            s = catalog[key]
            with wave.open(str(s.path)) as wav:
                self.assertEqual(
                    (wav.getnchannels(), wav.getframerate()), (1, media.SR)
                )
                self.assertEqual(
                    s.ms, (wav.getnframes() + media.RATE - 1) // media.RATE
                )
                self.assertTrue(0 <= s.mark < s.ms)
                self.assertIn("CC0", s.source)
        actions = (SCRIPTS.parent / "references/foley-actions.csv").read_text(
            encoding="utf8"
        )
        cues = story.reviewed_actions(actions, catalog)
        self.assertEqual([c.sound for c in cues], ["fx-rule"] * 3 + ["fx-rule-end"])
        self.assertEqual([c.at for c in cues], [300, 833, 1367, 1900])
        self.assertGreater(cues[-1].db, cues[0].db)

    def test_candidate_assets_and_repetition(self):
        import wave

        catalog = bank.builtins()
        for names, lo, hi in [
            (["card", "snap"], 70, 140),
            (["dot", "pop"], 50, 200),
            (["slide", "sweep"], 120, 200),
            (["glint", "knock"], 180, 400),
            (["title", "rustle"], 350, 650),
        ]:
            for key in names:
                sound = catalog[key]
                self.assertTrue(lo <= sound.ms <= hi)
                self.assertTrue(0 <= sound.mark < sound.ms)
                self.assertIn("CC0", sound.source)
                with wave.open(str(sound.path)) as wav:
                    self.assertEqual(wav.getnframes(), sound.ms * media.RATE)
                    self.assertEqual(
                        (wav.getnchannels(), wav.getframerate()), (1, media.SR)
                    )
        for times in [[1, 1.4, 1.8, 2.2], [1, 1.97, 2.84, 3.64], [1, 3, 5, 7]]:
            rows = (
                ",".join(story.ACTION_HEADER)
                + "\n"
                + "".join(
                    f"A{i},1,-,第{i}张卡片,{t},点音,卡片,card,同一组动作\n"
                    for i, t in enumerate(times)
                )
            )
            cues = story.reviewed_actions(rows, catalog)
            self.assertEqual(
                [c.at for c in cues if c.sound == "card"],
                [round(t * 1000) for t in times],
            )

    def test_table_reordered(self):
        links = story.match_shots(BOARD, story.subtitles(SUB))[2]
        self.assertEqual(
            [v[:2] for v in links.values()],
            [
                ("03A", ["3"]),
                ("001", ["1"]),
                ("002", ["2"]),
                ("004", ["4"]),
                ("006", []),
            ],
        )

    def test_heading_and_duplicate_ambiguity(self):
        subs = [
            story.Sub("001", 0, 500, "重复句"),
            story.Sub("002", 1000, 1500, "重复句"),
        ]
        board = "## 镜头 007\n台词：重复句\n\n## 镜头 03A\n时间：00:01-00:02\n台词：重复句\n画面：树叶"
        links = list(story.match_shots(board, subs)[2].values())
        self.assertEqual(links[0][1], [])
        self.assertEqual(links[1][:3], ("03A", ["002"], "树叶"))

    def test_many_to_one(self):
        board = "## 镜头 06\n台词：订单量翻了三倍。\n画面：数字"
        links = story.match_shots(board, story.subtitles(SUB))[2]
        self.assertEqual(links[0][1], ["2", "3"])

    def test_format_and_errors(self):
        self.assertEqual(story.stamp(story.moment("01:03:02,083")), "01:03:02.083")
        self.assertRaises(ValueError, story.subtitles, "1\n无时间")
        self.assertRaises(ValueError, story.subtitles, "")
        self.assertRaises(ValueError, story.moment, "nan")
        self.assertEqual(
            story.columns("| " + story.cell("a|b\n买 & 卖") + " |"), ["a|b\n买 & 卖"]
        )


class MediaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work = tempfile.TemporaryDirectory()
        cls.root = Path(cls.work.name).resolve() / "带 空格"
        cls.root.mkdir()
        cls.config = bank.CONFIG
        bank.CONFIG = cls.root / "library.txt"
        cls.movie = cls.root / "原片.mp4"
        cls.sub = cls.root / "字幕.srt"
        cls.board = cls.root / "分镜.md"
        cls.sub.write_text(SUB, encoding="utf-8-sig")
        cls.board.write_text(BOARD, encoding="utf8")
        # Use system FFmpeg for fixtures, including a source with 450 ms of audio delay.
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=size=240x136:rate=24:duration=31",
                "-itsoffset",
                "0.45",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=640:sample_rate=48000:duration=30",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                str(cls.movie),
            ],
            check=True,
        )

    @classmethod
    def tearDownClass(cls):
        bank.CONFIG = cls.config
        cls.work.cleanup()

    def project(self, **kwargs):
        return create(self.movie, self.sub, self.root / self._testMethodName, **kwargs)

    def test_import_rejects_wrong_source_or_syntax(self):
        p = self.project(offset=100)
        self.assertEqual(p.offset, 100)
        self.assertIn("00:00:12.000", p.body)
        for b in [
            p.body.replace(p.signature, "unknown"),
            p.body.replace("C0003", "C0002"),
            p.body.replace("| lift |", "| ../../x |"),
            p.body.replace("订单量 |", "订单数 |"),
            p.body.replace(story.HEADER, "| damaged |"),
            p.body.replace(" | -28 |", " | 0 |"),
        ]:
            self.assertRaises(ValueError, p.save, b)
        self.assertRaises(ValueError, p.render, False, 0, 19)
        self.assertRaises(ValueError, self.project, offset=9000)
        f = self.root / "无效.json"
        f.write_text("{}", encoding="utf8")
        self.assertRaises(ValueError, self.project, board=f)

    def test_sample_pcm_gain_restore(self):
        p = self.project(board=self.board)
        self.assertIn("需复核的原稿内容", (p.root / MERGE).read_text(encoding="utf8"))
        p.edit("C0003", refs="2,3", at=13600, sound="lift", db=-25)
        p.edit("C0004", at=26542, sound="flash", db=-27)
        version = p.version
        mix, stem = p.render(True)
        full = pcm(stem)
        self.assertEqual(len(full), 31000 * 144)
        self.assertTrue(any(full[13000 * 144 : 13100 * 144]))
        _, sample = p.render(False, 13000, 20)
        # 13 + 20 exceeds duration. The tool shifts the window to 11..31.
        self.assertEqual(pcm(sample), full[11000 * 144 :])
        _, sample = p.render(False, 13000 - 2200, 20)
        self.assertEqual(pcm(sample), full[10800 * 144 : 30800 * 144])
        self.assertEqual(media.probe(mix)[0], 31000)
        base = media.run(
            "ffmpeg", "-i", mix, "-vn", "-ac", "1", "-ar", 8000, "-f", "s16le", "pipe:1"
        )
        self.assertLess(max(base[:6000]), 3)
        self.assertTrue(any(base[9000:12000]))
        p.edit("C0004", delta=-3)
        revised = pcm(p.render(True)[1])
        self.assertEqual(revised[: 25892 * 144], full[: 25892 * 144])
        self.assertEqual(revised[26742 * 144 :], full[26742 * 144 :])
        self.assertNotEqual(revised, full)
        self.assertIn("-27 → -30", (p.root / "制作记录.md").read_text(encoding="utf8"))
        self.assertIn("-30 dBFS", (p.root / MERGE).read_text(encoding="utf8"))
        p.restore(version)
        self.assertEqual(pcm(p.render(True)[1]), full)
        self.assertEqual(self.board.read_text(encoding="utf8"), BOARD)

    def test_personal_sound_rename_and_pin(self):
        lib = self.root / "个人音效"
        lib.mkdir()
        original = lib / "个人声音.wav"
        shutil.copyfile(bank.builtins()["press"].path, original)
        p = self.project(library=lib)
        key = next(k for k in p.catalog if k.startswith("p-"))
        p.edit("V001", add=True, shot="03A", sound=key, at=15111, reason="点击")
        original.rename(lib / "重命名.wav")
        p = Project(p.root)
        self.assertTrue(p.listen(key).is_file())
        self.assertTrue(p.render(False)[0].exists())
        (p.hidden / "sounds" / (key + ".wav")).write_bytes(b"changed")
        self.assertRaises(ValueError, p.render, True)

    def test_repeat_and_update(self):
        p = self.project(board=self.board)
        p.edit(shot="03A", delta=-2)
        again = self.project(board=self.board)
        self.assertEqual(p.body, again.body)
        self.assertEqual(p.version, "v0002")
        updated = self.root / "新版.md"
        updated.write_text(BOARD.replace("柱顶", "数字定格"), encoding="utf8")
        second = self.project(board=updated)
        self.assertEqual(second.body, p.body)
        self.assertIn("数字定格", (p.root / "分镜变更.md").read_text(encoding="utf8"))
        self.assertEqual(second.version, "v0003")

    def test_short_vfr_all_silent(self):
        clip = self.root / "短片.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-i",
                str(self.movie),
                "-vf",
                "select='if(lt(t,1),1,not(mod(n,3)))'",
                "-fps_mode",
                "vfr",
                "-t",
                "4",
                "-c:v",
                "libx264",
                "-c:a",
                "aac",
                str(clip),
            ],
            check=True,
        )
        sub = self.root / "短字幕.srt"
        sub.write_text(SUB.split("\n\n")[0], encoding="utf8")
        p = create(clip, sub, self.root / self._testMethodName)
        self.assertAlmostEqual(p.duration, 4000, delta=45)
        sample, stem = p.render()
        self.assertLessEqual(abs(media.probe(sample)[0] - p.duration), 150)
        self.assertEqual(pcm(stem), bytes(p.duration * 144))
        pts = media.run(
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v",
            "-show_entries",
            "packet=pts_time",
            "-of",
            "csv=p=0",
            sample,
        )
        self.assertGreater(max(map(float, pts.splitlines())), 3.8)
        self.assertEqual(pcm(p.render(True)[1]), pcm(stem))

    def test_local_model_empty_result_keeps_score(self):
        from unittest.mock import MagicMock, patch

        from sfx import align

        p = self.project()
        mock = MagicMock()
        mock.WhisperModel.return_value.transcribe.return_value = ([], None)
        with patch.dict(sys.modules, {"faster_whisper": mock}):
            self.assertIn("没有可靠匹配", align(p, "C0003", "其它词", "small"))
            self.assertTrue(mock.WhisperModel.call_args.kwargs["local_files_only"])
        with patch.dict(sys.modules, {"faster_whisper": None}):
            self.assertIn("保留 SRT", align(p, "C0003", "三倍", "small"))
        self.assertEqual(p.body, Project(p.root).body)

    def test_moved_project_and_original(self):
        copied = self.root / "复制"
        copied.mkdir()
        src = copied / "原片.mp4"
        shutil.copyfile(self.movie, src)
        create(src, self.sub, copied / "制作")
        dest = self.root / "移动后"
        copied.rename(dest)
        p = Project(dest / "制作")
        p.verify()
        self.assertEqual(p.movie, dest / "原片.mp4")

    def test_frames_and_cli(self):
        p = self.project()
        n = media.frames(p.movie, p.root / "小段", 12.07, 1, 12)
        self.assertTrue(10 <= n <= 13)
        first = float(
            (p.root / "小段/帧时间.csv")
            .read_text(encoding="utf8")
            .splitlines()[1]
            .split(",")[1]
        )
        self.assertTrue(12.07 <= first < 12.12)
        entry = (
            [os.environ["VIDEO_SFX_CLI"]]
            if "VIDEO_SFX_CLI" in os.environ
            else [sys.executable, str(SCRIPTS / "sfx.py")]
        )
        for args in [
            ["doctor"],
            ["check", str(p.root)],
            ["sample", str(p.root), "--start", "3"],
        ]:
            subprocess.run([*entry, *args], check=True, capture_output=True, timeout=60)
        self.assertTrue((p.current / "样片-3000-28000/样片预览.mp4").is_file())

    def test_studio_import_render_and_play(self):
        p = self.project()
        entry = (
            [os.environ["VIDEO_SFX_CLI"]]
            if "VIDEO_SFX_CLI" in os.environ
            else [sys.executable, str(SCRIPTS / "sfx.py")]
        )
        with subprocess.Popen(
            [*entry, "studio", "--no-browser"],
            stdout=subprocess.PIPE,
            env={**os.environ, "VIDEO_SFX_HOME": str(self.root / "profile")},
        ) as process:
            try:
                url = urlsplit(process.stdout.readline().decode().strip())
                self.assertEqual(url.hostname, "127.0.0.1")
                conn = http.client.HTTPConnection(url.hostname, url.port, timeout=45)

                def request(op, **data):
                    conn.request(
                        "POST",
                        url.path + "run",
                        json.dumps(dict(op=op, **data)),
                        {
                            "Origin": "http://" + url.netloc,
                            "Content-Type": "application/json",
                        },
                    )
                    r = conn.getresponse()
                    self.assertEqual(r.status, 200)
                    result = json.loads(r.read())
                    self.assertNotIn("error", result)
                    return result

                self.assertIn("自检通过", request("status")["status"])
                opened = request("open", folder=str(p.root))
                args = {"project": opened["project"], "base": opened["base"]}
                imported = request(
                    "import", score=str(p.current / "音效分镜.md"), **args
                )
                self.assertEqual(imported["body"], p.body)
                result = request(
                    "sample", body=imported["body"], start="3", seconds=25, **args
                )
                conn.request(
                    "GET", url.path + result["video"], headers={"Range": "bytes=0-15"}
                )
                r = conn.getresponse()
                self.assertEqual(r.status, 206)
                self.assertEqual(r.read()[4:8], b"ftyp")
                request("exit")
                conn.close()
                self.assertEqual(process.wait(timeout=8), 0)
            finally:
                if process.poll() is None:
                    process.terminate()

    def actions(self, rows):
        path = self.root / (self._testMethodName + ".csv")
        path.write_text(
            ",".join(story.ACTION_HEADER) + "\n" + rows, encoding="utf-8-sig"
        )
        return path

    def test_tech_four_entries_edit_rerun_restore(self):
        times = [250, 780, 1230, 1620]
        # The fixture has four visible card arrivals, with nonuniform intervals.
        movie = self.root / "四张卡.mp4"
        boxes = ",".join(
            f"drawbox=x={i * 60}:y=40:w=50:h=60:color=white:t=fill:enable='gte(t,{t / 1000})'"
            for i, t in enumerate(times)
        )
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                f"color=size=240x136:rate=100:duration=2,{boxes}",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=300:duration=2",
                "-c:v",
                "libx264",
                "-c:a",
                "aac",
                str(movie),
            ],
            check=True,
        )
        sub = self.root / "卡片.srt"
        sub.write_text(SUB.split("\n\n")[0], encoding="utf8")
        table = self.actions(
            "".join(
                f"A{i},1,001,卡片{i}入场,{t / 1000},点音,四张卡,card,逐项展示\n"
                for i, t in enumerate(times, 1)
            )
        )
        dest = self.root / self._testMethodName
        entry = (
            [os.environ["VIDEO_SFX_CLI"]]
            if "VIDEO_SFX_CLI" in os.environ
            else [sys.executable, str(SCRIPTS / "sfx.py")]
        )
        subprocess.run(
            [
                *entry,
                "plan",
                str(movie),
                str(sub),
                "--style",
                "tech",
                "--actions",
                str(table),
                "--out",
                str(dest),
            ],
            check=True,
            capture_output=True,
            env={**os.environ, "VIDEO_SFX_HOME": str(self.root / "profile")},
        )
        p = Project(dest)
        self.assertEqual(p.style, "tech")
        before = p.validate(p.body)
        self.assertEqual([c.at for c in before], times)
        self.assertEqual({c.sound for c in before}, {"card"})
        self.assertEqual(before[-1].at - before[0].at, 1370)
        original = pcm(p.render(True)[1])
        version = p.version
        p.edit("A3", delta=-3)
        after = p.validate(p.body)
        self.assertEqual([c.id for c, d in zip(before, after) if c != d], ["A3"])
        revised = pcm(p.render(True)[1])
        self.assertNotEqual(original, revised)
        self.assertEqual(original[: 1227 * 144], revised[: 1227 * 144])
        self.assertEqual(original[1343 * 144 :], revised[1343 * 144 :])
        repeat = create(movie, sub, dest, actions=table)
        self.assertEqual((repeat.body, repeat.version), (p.body, p.version))
        self.assertRaises(ValueError, create, movie, sub, dest, style="restrained")
        repeat.restore(version)
        self.assertEqual(pcm(repeat.render(True)[1]), original)

    def test_caption_priority_render_and_manual_override(self):
        table = SCRIPTS.parent / "references/caption-actions.csv"
        p = self.project(style="tech", actions=table)
        original = pcm(p.render(True)[1])
        self.assertFalse(any(original[: 6900 * 144]))
        self.assertTrue(any(original[6900 * 144 : 7300 * 144]))
        p.edit("T3", sound="-", reason="改由线索引导")
        p.edit("T1", sound="glint", reason="改为突出线索")
        reopened = self.project(style="tech", actions=table)
        self.assertEqual(reopened.body, p.body)
        revised = pcm(reopened.render(True)[1])
        self.assertTrue(any(revised[4700 * 144 : 5100 * 144]))
        self.assertFalse(any(revised[5100 * 144 :]))

    def test_tech_no_guesses_or_duplicate_contacts(self):
        p = self.project(style="tech", board=self.board)
        self.assertTrue(all(c.sound == "-" for c in p.validate(p.body)))
        self.assertIn("待核", p.body)
        table = self.actions(
            "K,2,002,按键,12.1,已有,-,press,原声已有接触声\n"
            "T,2,002,按键,12.1,点音,按钮,press,同一动作不应再加声\n"
            "U,3,03A,数字变化,13.3,待核,-,lift,没有确认停稳时刻\n"
            "S,4,004,结尾,26,留白,-,-,听人声\n"
        )
        p = self.project(style="tech", actions=table)
        self.assertTrue(all(c.sound == "-" for c in p.validate(p.body)))
        self.assertIn("原声已有接触声", p.body)
        self.assertEqual(pcm(p.render(True)[1]), bytes(31000 * 144))

    def test_tech_cross_sentence_no_speech_and_spacing(self):
        table = self.actions(
            'A,"2,3",03A,柱顶,13.542,重音,-,lift,结果停稳\n'
            "B,-,04,旁注,14,重音,-,stone,次要强调\n"
            "C,-,05,图标一,18,点音,图标,slide,指示操作\n"
            "D,-,06,图标二,18.2,点音,图标,slide,指示操作\n"
            "E,-,07,换镜,21.9,重音,-,stone,另一结论\n"
            "F,-,08,标题,22,重音,-,title,新章节\n"
        )
        p = self.project(style="tech", actions=table, board=self.board)
        cues = {c.id: c for c in p.validate(p.body)}
        self.assertEqual(
            [cues[k].sound for k in "ABCDEF"],
            ["lift", "-", "slide", "slide", "-", "title"],
        )
        self.assertIn("3.8", cues["E"].reason)
        self.assertEqual(cues["A"].refs, "2,3")
        self.assertEqual(cues["C"].refs, "-")
        self.assertIn("延续 A", (p.root / MERGE).read_text(encoding="utf8"))
        self.assertEqual(sum(c.sound == "lift" for c in cues.values()), 1)

    def test_tech_invalid_inputs_leave_existing_score_intact(self):
        p = self.project(style="tech")
        row = "K,1,001,卡片,1,点音,卡,card,首张入场\n"
        for rows in [
            row + row,
            row + row.replace("K,", "D,").replace("card", "snap"),
            row.replace(",1,001", ",8,001"),
            row.replace(",1,点音", ",,点音"),
            row.replace("首张入场", ""),
            row.replace("点音", "猜测"),
        ]:
            with self.subTest(rows=rows):
                self.assertRaises(ValueError, self.project, actions=self.actions(rows))
                self.assertEqual(Project(p.root).body, p.body)
        p.edit("C0001", reason="手改决定")
        self.assertRaises(ValueError, self.project, actions=self.actions(row))
        self.assertEqual(Project(p.root).body, p.body)

    def test_tech_overlap_boundaries_and_overload(self):
        p = self.project(
            style="tech",
            actions=self.actions(
                "A,-,-,上涨,10.6,重音,-,lift,落在末柱\n"
                "B,-,-,卡片一,16,点音,卡,card,快速展开\n"
                "C,-,-,卡片二,16.05,点音,卡,card,快速展开\n"
                "D,-,-,收尾,30.09,重音,-,stone,转折\n"
            ),
        )
        full = pcm(p.render(True)[1])
        _, stem = p.render(False, 10125, 20)
        self.assertEqual(pcm(stem), full[10125 * 144 : 30125 * 144])
        report = (stem.parent / "复核.md").read_text(encoding="utf8")
        for word in ("中途接入", "重叠", "尾音延续", "00:00:16.050"):
            self.assertIn(word, report)
        self.assertRaises(ValueError, p.edit, "A", length=1200)
        p.edit("B", db=-3)
        p.edit("C", at=16000, db=-3)
        with self.assertRaisesRegex(ValueError, "过载"):
            p.render(True)

    def test_old_project_and_tech_studio(self):
        from studio import Studio

        old = self.project()
        self.assertFalse((old.hidden / "style.txt").exists())
        self.assertEqual(old.style, "restrained")
        self.assertIn("| lift |", old.body)
        self.assertRaises(ValueError, self.project, style="tech")
        self.assertEqual(old.body, Project(old.root).body)
        table = self.actions(
            "A,1,001,标记,0.4,点音,引导,glint,先引导注意\n"
            "B,1,001,揭晓,1.2,重音,引导,knock,后揭晓结果\n"
        )
        result = Studio().dispatch(
            {
                "op": "plan",
                "movie": str(self.movie),
                "subs": str(self.sub),
                "folder": str(self.root / "制作台科技"),
                "style": "tech",
                "actions": str(table),
            }
        )
        self.assertIn("科技口播", result["style"])
        self.assertIn("| glint |", result["body"])
        self.assertIn("| knock |", result["body"])

    def test_recorded_roll_preroll_and_tail(self):
        # A money roll starts 26 frames before its target at 30 fps.
        s = bank.builtins()["fx-revenue"]
        self.assertEqual(s.mark, 867)
        paths = {s.id: (s.path, s.mark)}
        cue = story.Cue("R", "1", "-", "", 1500, s.id, s.db, 0, 2, 40, "金额锁定")
        with tempfile.TemporaryDirectory() as tmp:
            full = Path(tmp) / "full.wav"
            part = Path(tmp) / "part.wav"
            peak = media.render_stem([cue], full, 0, 2200, paths)
            self.assertAlmostEqual(peak, s.db, places=2)
            media.render_stem([cue], part, 1050, 1750, paths)
            data = pcm(full)
            self.assertFalse(any(data[: 633 * 144]))
            self.assertTrue(any(data[633 * 144 : 1050 * 144]))
            self.assertTrue(any(data[1500 * 144 : 1750 * 144]))
            self.assertEqual(pcm(part), data[1050 * 144 : 1750 * 144])

    def test_buildup_enters_midway(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".sfx").mkdir()
            paths = bank.pin(Path(tmp), bank.builtins(), ["lift"])
            c = story.Cue("A", "1", "-", "", 13600, "lift", -25, 0, 2, 40, "柱顶")
            whole, part = Path(tmp) / "all.wav", Path(tmp) / "part.wav"
            media.render_stem([c], whole, 12000, 14600, paths)
            media.render_stem([c], part, 13000, 14100, paths)
            self.assertTrue(any(pcm(part)[:288]))
            self.assertEqual(pcm(whole)[1000 * 144 : 2100 * 144], pcm(part))


if __name__ == "__main__":
    unittest.main()
