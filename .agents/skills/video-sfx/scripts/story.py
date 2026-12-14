"""Markdown is the human-readable and executable cue sheet. No hidden second score."""

import csv
import html
import io
import re
from dataclasses import dataclass
from difflib import SequenceMatcher


def stamp(ms):
    sec, frac = divmod(ms, 1000)
    minute, sec = divmod(sec, 60)
    hour, minute = divmod(minute, 60)
    return f"{hour:02}:{minute:02}:{sec:02}.{frac:03}"


def moment(s):
    fields = str(s).replace("，", ".").replace(",", ".").strip().split(":")
    if not 1 <= len(fields) <= 3 or not all(re.fullmatch(r"\d+(\.\d+)?", x) for x in fields):
        raise ValueError(f"时间无效 {s}，请使用秒或 HH:MM:SS.mmm")
    return round(sum(float(x) * 60**i for i, x in enumerate(reversed(fields))) * 1000)


def plain(s):
    return re.sub(r"[^\w一-龥]", "", s.casefold())


def cell(s):
    return html.escape(str(s), quote=False).replace("|", "&#124;").replace("\n", "<br>")


def columns(line):
    return [
        html.unescape(v.strip().replace("<br>", "\n").replace("\\|", "|"))
        for v in re.split(r"(?<!\\)\|", line.strip().strip("|"))
    ]


@dataclass
class Sub:
    id: str
    start: int
    end: int
    text: str


def read_text(p):
    data = p.read_bytes()
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("gb18030")


def subtitles(s):
    subs = []
    for i, block in enumerate(re.split(r"\n[ \t]*\n+", s.replace("\r", "").strip()), 1):
        ls = block.strip().splitlines()
        if not ls:
            continue
        num = ls.pop(0).strip() if ls[0].strip().isdigit() else str(i)
        if len(ls) < 2 or "-->" not in ls[0]:
            raise ValueError(f"第 {i} 条 SRT 缺少时间或台词")
        start, end = (moment(x.strip().split()[0]) for x in ls[0].split("-->"))
        if end <= start or (subs and start < subs[-1].start):
            raise ValueError(f"第 {i} 条字幕时间倒序或时长无效")
        subs.append(Sub(num, start, end, "\n".join(ls[1:])))
    if not subs:
        raise ValueError("字幕为空")
    return subs


@dataclass
class Cue:
    id: str
    refs: str
    shot: str
    visual: str
    at: int
    sound: str
    db: float
    length: int
    fade_in: int
    fade_out: int
    reason: str

    def row(self):
        return (
            "| "
            + " | ".join(
                map(
                    cell,
                    [
                        self.id,
                        self.refs,
                        self.shot,
                        self.visual,
                        stamp(self.at),
                        self.sound,
                        f"{self.db:g}",
                        self.length,
                        self.fade_in,
                        self.fade_out,
                        self.reason,
                    ],
                )
            )
            + " |"
        )


HEADER = "| 编号 | 字幕 | 镜号 | 画面与依据 | 落点 | 素材 | 峰值dBFS | 裁长ms | 渐入ms | 渐出ms | 表达意图或留白原因 |"
DIVIDER = "|" + "---|" * 11


def parse_score(body, total, catalog, refs):
    cues, seen = [], set()
    in_table = False
    for lineno, l in enumerate(body.splitlines(), 1):
        if columns(l) == columns(HEADER):
            in_table = True
            continue
        if not in_table:
            continue
        if not l.strip().startswith("|"):
            in_table = False
            continue
        if re.fullmatch(r"[\s|:-]+", l):
            continue
        try:
            ids, ref, shot, visual, at, sound, db, limit, fi, fo, why = columns(l)
            c = Cue(
                ids,
                ref,
                shot,
                visual,
                moment(at),
                sound,
                float(db),
                int(limit),
                int(fi),
                int(fo),
                why,
            )
            if c.id in seen or not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", c.id):
                raise ValueError("编号重复或格式不对")
            if ref != "-" and not set(ref.split(",")).issubset(refs):
                raise ValueError("找不到对应字幕")
            if c.at < 0 or c.at >= total or not why.strip():
                raise ValueError("落点不在原片范围内或缺少意图")
            if not -90 <= c.db <= -3 or not all(
                0 <= x <= 30000 for x in (c.length, c.fade_in, c.fade_out)
            ):
                raise ValueError("峰值应为 -90 到 -3 dBFS，时长应为 0 到 30000 毫秒")
            if c.sound != "-":
                if sound not in catalog:
                    raise ValueError(f"未找到素材 {sound}")
                if c.length and c.length <= catalog[sound].mark:
                    raise ValueError("裁长会切掉素材落点")
            seen.add(c.id)
            cues.append(c)
        except ValueError as e:
            raise ValueError(f"音效表第 {lineno} 行有误，{e}") from e
    if not cues:
        raise ValueError("未找到可用的 Markdown 音效时间表。请使用本项目生成的音效分镜。")
    return cues


def patch_cue(body, cue, add=False):
    if add:
        return (
            body.rstrip()
            + "\n\n## 补充画面事件\n\n"
            + HEADER
            + "\n"
            + DIVIDER
            + "\n"
            + cue.row()
            + "\n"
        )
    out = []
    in_table = False
    for l in body.splitlines():
        if columns(l) == columns(HEADER):
            in_table = True
        elif not l.strip().startswith("|"):
            in_table = False
        elif in_table and columns(l)[0] == cue.id:
            l = cue.row()
        out.append(l)
    return "\n".join(out) + "\n"


def match_shots(board, subs):
    """Find Markdown table rows and heading-delimited shots. Never assign by row order."""
    lines = board.splitlines()
    records = []
    table_headers = {}
    i = 0
    while i + 1 < len(lines):
        if "|" in lines[i] and re.fullmatch(r"[\s|:-]+", lines[i + 1]) and "---" in lines[i + 1]:
            hdr = columns(lines[i])

            def find(pattern, hdr=hdr):
                return next(
                    (j for j, k in enumerate(hdr) if re.search(pattern, k, re.IGNORECASE)), None
                )

            n = find(r"镜号|镜头号|镜头编号|^编号$|^序号$|^ID$|shot|^镜头$")
            d = find(r"台词|原话|口播|配音|文案|字幕|对白|旁白|解说|dialog|voice")
            v = find(r"画面|动作|视觉|visual|景别")
            tim = find(r"时间|时码|time")
            if n is not None and d is not None:
                table_headers[i] = True
                i += 2
                while i < len(lines) and "|" in lines[i]:
                    vals = columns(lines[i])

                    def get(j, vals=vals):
                        return vals[j] if j is not None and j < len(vals) else ""

                    records.append((i, get(n), get(d), get(v), get(tim), "table"))
                    i += 1
                continue
        i += 1
    if not records:
        heads = [
            (
                i,
                re.match(
                    r"^#{1,6}\s*(?:(?:镜头|分镜|镜号|shot)\s*[:：#]?\s*)?([A-Za-z]*\d+[A-Za-z_-]*)(?:[^\w]|$)",
                    l,
                    re.IGNORECASE,
                ),
            )
            for i, l in enumerate(lines)
        ]
        heads = [(i, m.group(1)) for i, m in heads if m]
        for j, (i, name) in enumerate(heads):
            part = "\n".join(lines[i + 1 : heads[j + 1][0] if j + 1 < len(heads) else len(lines)])

            def field(keys, part=part):
                match = re.search(r"(?:" + keys + r")\s*[* ]*[:：]\s*[* ]*([^\n]+)", part)
                return match.group(1).strip() if match else ""

            records.append(
                (
                    i,
                    name,
                    field("台词|口播|对白|旁白|文案|解说|字幕") or part,
                    field("画面|动作|视觉"),
                    field("时间|时码"),
                    "head",
                )
            )
    links = {}
    normalized = [(sub, plain(sub.text)) for sub in subs]
    for index, name, words, visual, times, kind in records:
        words = plain(words)
        bounds = re.findall(r"(?:\d+:)?\d+:\d+(?:[.,]\d+)?", times)
        available = normalized
        if len(bounds) >= 2:
            a, b = map(moment, bounds[:2])
            available = [(s, t) for s, t in normalized if a < s.end and b > s.start]
        # A complete contiguous phrase outranks a fragment of a later recap.
        spans = []
        for i, (sub, text) in enumerate(available):
            if not text or not words.startswith(text):
                continue
            j = i
            whole = text
            while len(whole) < len(words) and j + 1 < len(available) and words.startswith(whole):
                j += 1
                whole += available[j][1]
            if whole == words:
                spans.append([s.id for s, _ in available[i : j + 1]])
        if words and not spans:
            for sub, text in available:
                if not text:
                    continue
                contained = min(len(words), len(text)) >= 3 and (words in text or text in words)
                if contained or SequenceMatcher(None, words, text).ratio() >= 0.80:
                    spans.append([sub.id])
        linked = spans[0] if name and len(spans) == 1 else []
        links[index] = (name, linked, visual, kind)
    return lines, table_headers, links


def merged(board, subs, cues, catalog):
    lines, headers, links = match_shots(board, subs)
    additions = {}
    used = set()
    review = []
    for idx in headers:
        additions[idx] = "音效设计与落点"
        additions[idx + 1] = "---"
    for i, (shot, refs, visual, kind) in links.items():
        info = []
        for c in cues:
            if not set(refs).intersection(c.refs.split(",")) and not (
                c.refs == "-" and c.shot == shot
            ):
                continue
            name = (
                f"{catalog[c.sound].title} ({c.sound}，{c.db:g} dBFS)" if c.sound != "-" else "留白"
            )
            prefix = "延续 " if c.id in used and c.sound != "-" else ""
            info.append(f"{prefix}{c.id} · {stamp(c.at)} {name} · {c.reason}")
            used.add(c.id)
        additions[i] = " / ".join(info) or "待核对 · 避免按行号猜测"
        if not refs:
            review.append(f"- 镜 {cell(shot)} 未能唯一匹配原句，请对照原片。")
    result = ["<!-- video-sfx merged -->"]
    for i, line in enumerate(lines):
        if i in additions:
            if i in links and links[i][-1] == "head":
                line += "\n\n> 音效设计　" + cell(additions[i]) + "\n"
            else:
                line = line.rstrip().rstrip("|") + "| " + cell(additions[i]) + " |"
        result.append(line)
    other = [c for c in cues if c.id not in used]
    if other:
        result += ["", "## 待关联与补充声音", "", HEADER, DIVIDER, *[c.row() for c in other]]
    if re.search(r"音效|声音设计|拟音|环境音|\bsfx\b", board, re.IGNORECASE):
        review.append("- 原稿包含声音指示，已原样保留。请核对旧要求与新增音效是否冲突。")
    if review:
        result += ["", "## 需复核的原稿内容", "", *review]
    return "\n".join(result) + "\n"


STYLES = {"restrained": "克制叙事", "tech": "科技口播（实验）"}
ACTION_HEADER = ["编号", "字幕", "镜号", "画面", "落点", "角色", "组", "素材", "理由"]
TAP_GAP_MS = 1200
ACCENT_GAP_MS = 3800


def cue_gap(previous_role, role):
    return TAP_GAP_MS if previous_role == role == "点音" else ACCENT_GAP_MS


def upcoming_accents(actions, existing):
    """A run of independent taps may yield to its next independent accent.

    Never look through a deliberate group. Silent rows and sounds already
    supplied by the source cannot claim a slot in the added track.
    """
    reserved = {}
    accent = None
    for at, ident, _, _, _, role, group, key, _ in reversed(actions):
        if key == "-" or at in existing:
            continue
        if group != "-":
            accent = None
        elif role == "重音":
            accent = at, ident
        elif accent and accent[0] - at < ACCENT_GAP_MS:
            reserved[ident] = accent
    return reserved


def reviewed_actions(text, catalog):
    """Only an explicitly timed, reviewed action can request a sound. Times are video PTS."""
    rows = csv.reader(io.StringIO(text), strict=True)
    if next(rows, None) != ACTION_HEADER:
        raise ValueError("动作表首行应为 " + ",".join(ACTION_HEADER))
    actions = []
    for row in rows:
        if not row:
            continue
        if len(row) != len(ACTION_HEADER):
            raise ValueError(f"动作表第 {rows.line_num} 行列数不对")
        ident, refs, shot, visual, at, role, group, key, reason = map(str.strip, row)
        if not all((ident, refs, visual, at, group, reason)) or reason == "-":
            raise ValueError(f"动作表第 {rows.line_num} 行缺少编号、字幕、画面、落点、组或理由")
        if role not in ("点音", "重音", "已有", "留白", "待核"):
            raise ValueError(f"{ident} 角色应为点音、重音、已有、留白或待核")
        if role not in ("点音", "重音"):
            key = "-"
        elif key not in catalog or visual == "-":
            raise ValueError(f"{ident} 请填写动作依据与有效素材，证据不足用待核")
        actions.append((moment(at), ident, refs, shot or "-", visual, role, group, key, reason))

    if not actions:
        raise ValueError("动作表没有记录，尚无确认的动作时请省略 --actions")
    actions.sort()
    existing = {at: ident for at, ident, _, _, _, role, *_ in actions if role == "已有"}
    reserved = upcoming_accents(actions, existing)
    cues = []
    timbres = {}
    previous = None
    for at, ident, refs, shot, visual, role, group, key, why in actions:
        label = role if group == "-" else f"{role} · {group}"
        db = catalog[key].db if key != "-" else -28
        if group != "-" and role == "点音" and timbres.setdefault(group, key) != key:
            raise ValueError(f"{ident} 同组点音请复用 {timbres[group]}")
        if key != "-" and at in existing:
            why = f"原声已有 {existing[at]}（{stamp(at)}），暂缓 {key}。{why}"
            key = "-"
        if key != "-" and previous:
            last, last_id, last_group, last_role = previous
            # A series of taps may lead into one accent. An accent ends the exception.
            follows_tap = group != "-" and group == last_group and last_role == "点音"
            gap = cue_gap(last_role, role)
            if at == last or (at - last < gap and not follows_tap):
                conflict = "落点相同" if at == last else f"间隔不足 {gap / 1000:g} 秒"
                why = f"与 {last_id}（{stamp(last)}）{conflict}，暂缓 {key}。{why}"
                key = "-"
        if key != "-" and ident in reserved:
            target, target_id = reserved[ident]
            why = f"为重音 {target_id}（{stamp(target)}）留出空间，暂缓 {key}。{why}"
            key = "-"
        if key != "-":
            previous = at, ident, group, role
        cues.append(Cue(ident, refs, shot, visual, at, key, db, 0, 2, 40, f"【{label}】{why}"))
    return cues


def apply_actions(draft, actions, catalog):
    """Replace only the silent placeholders covered by reviewed events."""
    events = reviewed_actions(actions, catalog)
    covered = {ref for c in events for ref in c.refs.split(",")}
    if not (covered - {"-"}).issubset({c.refs for c in draft}) or any(
        "-" in c.refs.split(",") and c.refs != "-" for c in events
    ):
        raise ValueError("动作表中找不到对应字幕，无台词时单独写 -")
    remaining = [c for c in draft if c.refs not in covered]
    return sorted(remaining + events, key=lambda c: c.at)


CUT_PATTERN = r"切镜|硬切|直切|跳切|切到|切回|切至|切入|镜头切换|切换镜头"


def ordinary_cut(visual):
    """Use a shot description, never dialogue or a frame-difference peak alone."""
    return bool(re.search(CUT_PATTERN, visual)) and not re.search(
        rf"(?:不|无|没有|避免|无需|不要|未)(?:再|做|使用)?(?:{CUT_PATTERN})|静音|不加音效", visual
    )


def design(subs, board, ms, catalog, offset, analysis, style="restrained"):
    if style not in STYLES:
        raise ValueError("未知的项目风格")
    _, _, links = match_shots(board, subs)
    levels, peaks, changes = analysis
    cues = []
    last = -4500
    last_role = None
    last_used = {}
    for i, s in enumerate(subs):
        a, b = s.start + offset, min(ms, s.end + offset)
        if b <= 0 or a >= ms:
            raise ValueError(f"字幕 {s.id} 超出视频，检查版本或 --offset-ms")
        a = max(0, a)
        matches = [k for k in links.values() if s.id in k[1]]
        shot = "、".join(k[0] for k in matches) or "-"
        visual = " / ".join(k[2] for k in matches if k[2]) or "待核画面"
        text = s.text
        at = a
        options = []
        role = "重音"
        why = "留白，让观众听清叙述。"
        if style == "tech":
            why = "待核连续帧与原声，未确认具体动作，保留人声。"
        elif re.search("翻页|翻开|纸张", visual):
            role = "点音"
            options, why = ["paper"], "用翻页声带出新信息，需复看动作。"
        elif re.search("按键|点击|敲击", visual):
            role = "点音"
            options, why = ["press"], "轻点提示操作完成，需复看动作。"
        elif re.search("但是|然而|可账上|没想到|却|反而|偏偏", text):
            why = "刻意留白，让反差由语气传达。"
        elif re.search("如果|假如|是否", text) and ("？" in text or "?" in text):
            why = "把问题交给听众，不提前暗示答案。"
        elif re.search("上升|增长|翻了|上涨|暴涨|提升|突破", text + visual):
            options, why = ["lift", "flash", "draw"], "用渐强带出增长预期，复看数字停稳的时刻。"
            at = max(a, b - min((b - a) // 5, 320))
        elif re.search("为什么|到底|怎么会|谁能|如果|悬念|究竟", text):
            options, why = ["mist", "haze"], "用轻微的空气感引入悬念，给回答留空间。"
            at = max(a, min(b - 180, a + 1650))
        elif re.search("关键|真正|结论|意味着|本质|答案|决定|最终", text):
            options, why = ["felt", "depth", "stone"], "轻落一次，提示结论。"
        elif any(ids[0] == s.id and ordinary_cut(v) for _, ids, v, _ in matches):
            role = "点音"
            options, why = ["cut"], "普通切镜用短掠声衔接，复核新镜首帧和原声。"
        elif re.search("转场|切换|推镜|推进|划过", visual) and not re.search(CUT_PATTERN, visual):
            role = "点音"
            options, why = ["silk", "arc", "cut"], "轻声衔接画面，避免突兀。"
        if options:
            # A proposal only. A visual change is not proof of an action.
            nearby = [k for k, v in changes.items() if a <= k < b and abs(k - at) < 480 and v >= 20]
            if nearby and "悬念" not in why:
                at = min(nearby, key=lambda x: abs(x - at))
                visual += f" · 约 {at / 1000:g}s 有画面变化"
            gap = cue_gap(last_role, role)
            if at - last < gap:
                options = []
                why = f"与上一处声音间隔不足 {gap / 1000:g} 秒，保留人声。"
            elif max(peaks[max(0, at // 100 - 1) : at // 100 + 2] or [-96]) > -3:
                options = []
                why = "原声已有强峰值，先保留原声。"
        sound = "-"
        db = -28
        length = 0
        if options:
            options = [k for k in options if k in catalog and catalog[k].mark <= at < b]
            if options:
                sound = min(options, key=lambda k: last_used.get(k, -1))
                last = at
                last_role = role
                last_used[sound] = at
                audio = catalog[sound]
                local = levels[max(0, at // 100 - 2) : at // 100 + 3]
                db = audio.db - (3 if local and max(local) > -17 else 0)
                if audio.category == "氛围":
                    length = min(audio.ms, b - at + audio.mark)
            else:
                why = "没有合适的声音，先留白。"
        cues.append(
            Cue(
                f"C{i + 1:04}",
                s.id,
                shot,
                visual,
                max(0, min(ms - 1, at)),
                sound,
                db,
                length,
                2,
                180 if length else 40,
                why,
            )
        )
    return cues


def write_score(subs, cues, signature, offset, style="restrained"):
    out = [
        "# 口播音效分镜",
        "",
        f"<!-- video-sfx {signature} -->",
        "",
        "按原字幕列出台词。落点用原片时间，素材 - 表示保留原声。裁长 0 表示播放到素材结尾。",
        f"字幕对齐偏移 {offset:+d} ms。初稿中的重音和画面提示须结合原片核对。",
        "",
    ]
    if style == "tech":
        out += ["风格 · 科技口播（实验）。动作按原片绝对时间登记，未核实处保留原声。", ""]
    starts = [0]
    for i, s in enumerate(subs[1:], 1):
        if (
            s.start - subs[starts[-1]].start >= 18000
            or s.start - subs[i - 1].end > 2000
            or (
                re.search(r"^(但是|然而|接下来|第二|最后|真正|可账上)", s.text)
                and i - starts[-1] >= 2
            )
        ):
            starts.append(i)
    by_sub = {}
    for c in cues:
        by_sub.setdefault(c.refs.split(",")[0], []).append(c)
    for j, start in enumerate(starts):
        stop = starts[j + 1] if j + 1 < len(starts) else len(subs)
        part = [c for s in subs[start:stop] for c in by_sub.get(s.id, [])]
        if style == "tech":
            part.sort(key=lambda c: c.at)
            idea = "动作与口播核对" if part else "沿用跨句动作"
        elif re.search("但是|可账上|反而|竟然|却", "".join(s.text for s in subs[start:stop])):
            idea = "转折前收声，让反差落在人声上"
        else:
            idea = next(
                (c.reason.split("，")[0] for c in part if c.sound != "-"),
                "保留人声，让叙述自然展开",
            )
        out += [f"## {j + 1:02} · {idea}", "", "| SRT | 原始时间 | 原台词 |", "|---|---|---|"]
        for sub in subs[start:stop]:
            out.append(f"| {sub.id} | {stamp(sub.start)} – {stamp(sub.end)} | {cell(sub.text)} |")
        if part:
            out += ["", HEADER, DIVIDER, *[c.row() for c in part], ""]
        else:
            out.append("")
    silent = by_sub.get("-")
    if silent:
        out += ["## 无台词动作", "", HEADER, DIVIDER, *[c.row() for c in silent], ""]
    return "\n".join(out)
