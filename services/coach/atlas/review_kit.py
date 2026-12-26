"""Read-only coaching drafts. Only the authenticated user can export a selection."""

import csv
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import html
import io
import itertools
import json
import re
import sqlite3
import time
from typing import Annotated, Literal
from uuid import uuid5, NAMESPACE_URL
import zipfile

from pydantic import Field, StrictInt, model_validator
from . import appointments, evidence
from .domain import Record, check
from .review import BEIJING


class Recall(Record):
    front: str = Field(min_length=1, max_length=180, pattern=r"^[^\x00-\x1F]+$")
    back: str = Field(min_length=1, max_length=420, pattern=r"^[^\x00-\x1F]+$")


class Deck(Record):
    cards: list[Recall] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def distinct(self):
        keys = ["".join(c.front.casefold().split()) for c in self.cards]
        check(len(keys) == len(set(keys)), "请合并重复卡片")
        return self


class Session(Record):
    title: str = Field(min_length=1, max_length=80, pattern=r"^[^\x00-\x1F]+$")
    day: StrictInt = Field(
        ge=0,
        le=60,
        description="北京时间距今天数，今天为 0。按已有约定时省略。",
        default=0,
    )
    clock: str | None = Field(
        default=None, pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$"
    )
    minutes: StrictInt | None = Field(default=None, ge=5, le=120)


class Schedule(Record):
    sessions: list[Session] = Field(min_length=1, max_length=6)
    use_routine: bool = False


def arrange(plan, now, routine=None):
    result = []
    cursor = now
    today = datetime.fromtimestamp(now, BEIJING)
    for s in plan.sessions:
        if plan.use_routine:
            check(
                routine and not (s.clock or s.day or s.minutes),
                "沿用已有约定时只填 title",
            )
            start = int(appointments.following(routine, cursor))
            duration = routine["minutes"]
        else:
            check(s.clock, "请提供 HH:MM 时刻")
            h, m = map(int, s.clock.split(":"))
            start = int(
                (today + timedelta(days=s.day))
                .replace(hour=h, minute=m, second=0, microsecond=0)
                .timestamp()
            )
            duration = s.minutes or 10
        check(start > now and start >= cursor, "请按先后安排未来时段，不能重叠")
        cursor = start + 60 * duration
        result.append(dict(title=s.title, start=start, end=cursor))
    return result


def requests(text):
    choices = {}
    for name, pattern in (
        (
            "draft_cards",
            r"(?<![a-z])anki(?![a-z])|闪卡|复习卡|记忆卡|抽认卡|制卡|错题卡|问答卡|背诵卡|做成卡片",
        ),
        (
            "draft_schedule",
            r"日历|导出日程|复习日程|\.ics\b|安排.{0,5}复习|排进日程|复习时间表",
        ),
    ):
        if re.search(pattern, text, re.I) and not re.search(
            r"(?:不(?:要|用|想|必)?|别|取消|禁止)[^，。；、]{0,8}(?:" + pattern + ")",
            text,
            re.I,
        ):
            choices[name] = True
    return choices


def card_count(text):
    """Only constrain an explicit production quantity, never a card index."""
    matches = re.findall(
        r"(?:生成|做成|做|制作|导出|整理成|给我|制成|要|仅限|只出)\s*([1-8一二两三四五六七八])\s*张",
        text,
    )
    if len(matches) == 1:
        n = matches[0].replace("两", "二")
        return int(n) if n.isdigit() else "一二三四五六七八".index(n) + 1


def context(state, turn):
    """Use a quoted or immediately preceding preview only for explicit follow-ups."""
    choices = requests(turn.text)
    previous = {}
    if (
        state["history"]
        and re.search(
            "刚才|之前|上次|那张|这张|改到|改成|推迟|提前|第.{1,2}[张次]|重新导出|再加",
            turn.text,
        )
        and not re.search("不要|不用|取消|先别|别改", turn.text)
    ):
        row = next(
            (
                r
                for r in reversed(state["history"])
                if not turn.quote_id or r.get("id") == turn.quote_id
            ),
            {},
        )
        if row.get("_kit", {}).get("node") == state.get("current"):
            items = visible(state, row, evidence.unavailable_sources(state)) or {}
            if not choices and items:
                if "cards" in items and re.search("张|背面|正面|卡片", turn.text):
                    choices["draft_cards"] = True
                if "sessions" in items and re.search(
                    "次|推迟|提前|点|时长|分钟|周[一二三四五六日天]|[0-9]:", turn.text
                ):
                    choices["draft_schedule"] = True
                if "重新导出" in turn.text:
                    if "cards" in items:
                        choices["draft_cards"] = True
                    if "sessions" in items:
                        choices["draft_schedule"] = True
            if "draft_cards" in choices and items.get("cards"):
                previous["cards"] = items["cards"]
            if "draft_schedule" in choices and items.get("sessions"):
                previous["sessions"] = [
                    dict(
                        title=e["title"],
                        beijing=datetime.fromtimestamp(e["start"], BEIJING).isoformat(
                            timespec="minutes"
                        ),
                        minutes=(e["end"] - e["start"]) // 60,
                    )
                    for e in items["sessions"]
                ]
    return dict(
        available=list(choices),
        requested_cards=card_count(turn.text),
        beijing=datetime.now(BEIJING).isoformat(timespec="minutes"),
        routine=state.get("routine"),
        previous=previous,
    )


def wants_files(text):
    if re.search("如何|怎么|是什么|介绍|先别|只问|能不能用|是否支持", text):
        return False
    return bool(
        re.search(
            "生成|制作|制卡|导出|帮我做|做[一二三四五六七八两0-9张个成]|做成|安排到|加到|放进|发我|整理成",
            text,
        )
    )


def needs_draft(text, reply):
    if re.search(
        "已整理|已生成|已准备|勾选|点击|下载|已安排|已导出|已添加|已保存|导入即可|已同步",
        reply,
    ):
        return True
    return wants_files(text) and not re.search(
        "[？?]|还缺|需要你|无法核实|暂时无法|请提供|请先告诉", reply
    )


PROMPT = """review_tools 仅用于生成用户可勾选的草稿。用户想制作时调用对应工具，两种都要时分别调用。若只咨询用法或缺关键事实就直接回答或问一个问题。先按需 read_attempts、read_reference、measure、compose_skills；以学员实际错因设计正面单一问题、背面最短判据或反例，至少一次换例，不能把假设当成学员错误。禁止在卡片和日历写入个人信息、代码仓库链接或隐藏答案。日程标题是可直接做的动作，day 为北京时间距今天数，尊重指定时长和日期。用户要求沿用已有约定时设置 use_routine=true 且各项只填 title。已生成草稿后只用 action=teach，简洁指出先做什么，勿重复卡片。未调用成功不得声称有附件。没有保存、同步、发通知或修改约定的权限。"""


def visible(state, row, hidden):
    kit = row.get("_kit")
    if (
        kit
        and kit["scope"]
        and state.get("scopes", {}).get(kit["node"]) == kit["scope"]
        and row["id"] not in hidden
        and not hidden.intersection(kit["sources"])
    ):
        return kit["items"]


class Export(Record):
    kind: Literal["anki", "txt", "calendar", "event"]
    selected: list[Annotated[StrictInt, Field(ge=0, le=7)]] = Field(
        min_length=1, max_length=8
    )
    revision: StrictInt


def plain(cards):
    out = io.StringIO()
    out.write("#separator:Tab\n#html:false\n#columns:Front\tBack\n")
    writer = csv.writer(out, delimiter="\t", quoting=csv.QUOTE_ALL, lineterminator="\n")
    for c in cards:
        writer.writerow([c["front"], c["back"]])
    return out.getvalue().encode()


def package(cards, identity, label="复习"):
    import genanki

    digest = sha256(identity.encode()).hexdigest()
    title = re.sub(r"[^\w\- ]", "", label).strip()[:36] or "复习"
    deck = genanki.Deck(1_000_000_000 + int(digest[:7], 16), "AtlasMind::" + title)
    model = genanki.Model(
        1730214601,
        "AtlasMind 回忆",
        fields=[{"name": "Front"}, {"name": "Back"}],
        templates=[
            {
                "name": "回忆",
                "qfmt": "{{Front}}",
                "afmt": "{{FrontSide}}<hr id=answer>{{Back}}",
            }
        ],
    )
    for card in cards:
        deck.add_note(
            genanki.Note(
                model=model,
                fields=[html.escape(card[k]) for k in ("front", "back")],
                guid=genanki.guid_for("AtlasMind", identity, card["front"]),
            )
        )
    # genanki's path-based writer leaves a temporary SQLite file on disk.
    now = time.time()
    db = sqlite3.connect(":memory:")
    try:
        genanki.Package(deck).write_to_db(
            db.cursor(), now, itertools.count(int(now * 1000))
        )
        db.commit()
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("collection.anki2", db.serialize())
            z.writestr("media", "{}")
        return out.getvalue()
    finally:
        db.close()


def fold(line):
    current = bytearray()
    for char in line:
        b = char.encode()
        if len(current) + len(b) > 75:
            yield bytes(current)
            current = bytearray(b" ")
        current.extend(b)
    yield bytes(current)


def calendar(events, identity):
    def stamp(t):
        return datetime.fromtimestamp(t, timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//AtlasMind//Practice//ZH",
        "CALSCALE:GREGORIAN",
    ]
    for e in events:
        title = re.sub(r"([\\;,])", r"\\\1", e["title"])
        uid = uuid5(NAMESPACE_URL, f"{identity}/{e['start']}/{title}")
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{uid}@atlasmind",
                "DTSTAMP:" + stamp(time.time()),
                "DTSTART:" + stamp(e["start"]),
                "DTEND:" + stamp(e["end"]),
                "SUMMARY:" + title,
                "END:VEVENT",
            ]
        )
    lines.append("END:VCALENDAR")
    return b"".join(part + b"\r\n" for line in lines for part in fold(line))


def export(items, body, identity, label="复习"):
    rows = items.get("sessions" if body.kind in ("event", "calendar") else "cards", [])
    indexes = body.selected
    check(
        len(indexes) == len(set(indexes)) and max(indexes) < len(rows), "请选择有效条目"
    )
    chosen = [rows[i] for i in sorted(indexes)]
    if body.kind in ("calendar", "event"):
        check(all(e["start"] > time.time() for e in chosen), "已有日程过期，请重新选择")
        if body.kind == "event":
            check(len(chosen) == 1, "一次只能编辑一项日程")
            return json.dumps(chosen[0]).encode(), "json", "application/json"
        return calendar(chosen, identity), "ics", "text/calendar"
    if body.kind == "txt":
        return plain(chosen), "txt", "text/plain"
    return package(chosen, identity, label), "apkg", "application/octet-stream"
