import io
import sqlite3
import time
import zipfile
import pytest
from atlas import (
    review_kit as kit,
    model,
    domain,
    public_sources,
    github_review,
    handbook,
)
from test_api import core  # noqa: F401
from test_discovery import add, other_client
from test_agent import scripted, tool
from test_domain import advance, create

LINK = "https://github.com/octocat/Hello-World/pull/12045"
CARDS = [
    dict(front="检查成功意味着什么？", back="仅已配置的检查通过。"),
    dict(front="边界输入", back="<img src=x> & 空列表"),
]
SESSIONS = [
    dict(title="写出失败用例", day=1, clock="19:30"),
    dict(title="换例练习，复测;输入,甲" + "字" * 40, day=3, clock="09:00", minutes=20),
]


def test_combine(monkeypatch):
    s = create()
    t = advance(s, search=True)
    t.text = f"帮我复盘 {LINK} ，做成 Anki 复习卡和日历"
    monkeypatch.setattr(
        public_sources,
        "lookup",
        lambda k, v: [dict(title="公开改动", url=v, summary="未见检查记录")],
    )
    calls = scripted(
        monkeypatch,
        [
            tool("read_reference", key="regression"),
            tool("compose_skills", steps=["contrast", "observe"]),
            tool("draft_cards", cards=CARDS),
            tool("draft_schedule", sessions=SESSIONS),
            dict(
                content='{"action":"teach","reply":"用同一个输入对比改动前后行为。[1]"}'
            ),
        ],
    )
    d, refs = model.decide(s, t, {})
    names = {f["function"]["name"] for f in calls[0]["tools"]}
    assert not names & {"web_search", "edit_graph"}
    assert "未见检查记录" in str(calls[0]) and refs[0]["url"] == LINK
    assert "draft_cards" not in {f["function"]["name"] for f in calls[-1]["tools"]}
    assert d._lesson_path["actions"] == ["contrast", "observe"]
    domain.apply(s, t, d, {})
    row = s["history"][-1]
    assert kit.visible(s, row, set())["cards"] == CARDS
    row["_kit"]["sources"] = ["changed"]
    assert not kit.visible(s, row, {"changed"})
    s["scopes"][s["current"]] = "new"
    assert not kit.visible(s, row, set())


def test_api_export(core, monkeypatch):  # noqa: F811
    c, _ = core
    p = add(c, "paper")
    calls = scripted(
        monkeypatch,
        [
            tool("draft_cards", cards=CARDS),
            tool("draft_schedule", sessions=SESSIONS),
            dict(content='{"action":"teach","reply":"先试第一题。"}'),
        ],
    )
    response = c.post(
        p + "/turn",
        json=dict(
            request_id="cards", revision=0, text="生成 Anki 和复习日历", search=False
        ),
    )
    assert response.status_code == 200, response.text[:120]
    row = c.get(p + "/history").json()["items"][-1]
    assert row["kit"]["cards"] == CARDS and "_kit" not in row
    url = p + "/history/cards/export"
    body = dict(revision=1, kind="txt", selected=[0])
    assert other_client().post(url, json=body).status_code == 404
    data = c.post(url, json=body)
    assert (
        data.headers["cache-control"] == "no-store"
        and "检查成功" in data.text
        and "边界输入" not in data.text
    )
    for extra, code in [
        (dict(revision=0), 409),
        (dict(selected=[True]), 422),
        (dict(selected=[0, 0]), 422),
        (dict(selected=[2]), 422),
        (dict(kind="event", selected=[0, 1]), 422),
    ]:
        assert c.post(url, json=body | extra).status_code == code
    assert (
        c.post(url, json=body | dict(kind="event")).json() == row["kit"]["sessions"][0]
    )
    assert b"BEGIN:VEVENT" in c.post(url, json=body | dict(kind="calendar")).content
    assert len(calls) == 3 and c.get(p).json()["revision"] == 1


def test_anki_guid_and_markup():
    pytest.importorskip("genanki")

    def read(cards, key):
        with zipfile.ZipFile(io.BytesIO(kit.package(cards, key))) as z:
            db = sqlite3.connect(":memory:")
            db.deserialize(z.read("collection.anki2"))
            result = db.execute("SELECT guid,flds FROM notes ORDER BY id").fetchall()
            assert db.execute("select count(*) from cards").fetchone()[0] == len(cards)
            assert db.execute("pragma integrity_check").fetchone() == ("ok",)
            db.close()
            return result

    first = read(CARDS, "coach")
    assert (
        first[0] == read(CARDS[:1], "coach")[0]
        and first[0] != read(CARDS[:1], "other")[0]
    )
    assert "&lt;img" in first[1][1] and "空列表" in first[1][1]


def test_calendar():
    now = time.time()
    events = kit.arrange(kit.Schedule(sessions=SESSIONS), now)
    data = kit.calendar(events, "id")
    # Check adjacent escaped punctuation at the RFC byte level. icalendar 6
    # unescapes this particular combination twice when parsing a full event.
    special = kit.calendar([events[0] | dict(title=chr(92) + ",")], "id")
    assert b"SUMMARY:" + b"\\" * 3 + b",\r\n" in special
    assert max(map(len, data.split(b"\r\n"))) <= 75
    assert b"\r\n " in data and data.endswith(b"END:VCALENDAR\r\n")
    cal = pytest.importorskip("icalendar").Calendar.from_ical(data)
    rows = cal.walk("VEVENT")
    assert len(rows) == 2 and str(rows[1]["summary"]) == SESSIONS[1]["title"]
    assert rows[0].decoded("dtstart").timestamp() == events[0]["start"]


def test_routine_and_validation():
    now = time.time()
    events = kit.arrange(
        kit.Schedule(
            sessions=[dict(title="尝试"), dict(title="换例")], use_routine=True
        ),
        now,
        dict(days=[2], clock="18:30", minutes=20),
    )
    assert events[1]["start"] - events[0]["start"] == 7 * 86400
    assert events[0]["end"] - events[0]["start"] == 1200
    with pytest.raises(ValueError):
        kit.arrange(kit.Schedule(sessions=SESSIONS[::-1]), now)
    with pytest.raises(ValueError):
        kit.Session(title="注入\r\nATTENDEE:evil")
    with pytest.raises(ValueError):
        kit.Deck(cards=CARDS * 2)
    assert kit.requests("不要做复习卡，只导出日历") == {"draft_schedule": True}


@pytest.mark.parametrize(
    "text",
    [
        "不要打开 " + LINK,
        "离线 " + LINK,
        LINK + "?token=bad",
        LINK + "#x",
        LINK + " " + LINK,
        LINK.replace("github.com", "github.com.evil"),
        LINK.replace("github.com", "github.com@evil"),
    ],
)
def test_no_lookup(text):
    assert not public_sources.offers(text)


def test_changes(monkeypatch):
    def fetch(c, path):
        assert str(c.base_url) == "https://api.github.com/repos/octocat/Hello-World/"
        if "check-runs" in path:
            return dict(
                total_count=2,
                check_runs=[
                    dict(head_sha="a" * 40, status="completed", conclusion="failure"),
                    dict(head_sha="a" * 40, status="in_progress"),
                ],
            )
        if "files" in path:
            return [
                dict(
                    filename="test_secret.py", additions=2, deletions=1, patch="SECRET"
                )
            ]
        return dict(head=dict(sha="a" * 40), base=dict(sha="b" * 40), changed_files=1)

    monkeypatch.setattr(github_review, "fetch", fetch)
    row = github_review.lookup(LINK)[0]
    assert all(k in row["summary"] for k in ("测试文件 1", "failure×1", "未完成×1"))
    assert "secret" not in str(row).lower()


@pytest.mark.parametrize(
    "text,key",
    [
        ("可用性测试", "usability"),
        ("数值复现", "reproduce"),
        ("回归测试", "regression"),
        ("图表选型", "chart"),
        ("跨八度", "octave"),
        ("交错练习", "interleave"),
        ("执行摘要", "summary"),
    ],
)
def test_new_methods(text, key):
    assert handbook.recommend("", text)[0] == key


def test_no_phantom_kit_and_followup(monkeypatch):
    s = create()
    t = advance(s, search=False)
    t.text = "生成两张复习卡和日历"
    calls = scripted(
        monkeypatch,
        [
            dict(content='{"action":"teach","reply":"已经准备好了，点击下载。"}'),
            tool("draft_cards", cards=CARDS),
            tool("draft_schedule", sessions=SESSIONS),
            dict(content='{"action":"teach","reply":"先试第一题。"}'),
        ],
    )
    d, _ = model.decide(s, t, {})
    assert "附件尚未生成" in calls[1]["messages"][-1]["content"]
    domain.apply(s, t, d, {})
    follow = advance(s, search=False)
    follow.text = "第二次改到明天 20:00"
    data = kit.context(s, follow)
    assert data["available"] == ["draft_schedule"] and "cards" not in data["previous"]
    assert len(data["previous"]["sessions"]) == 2
    follow.text = "第二张背面精简一些"
    assert kit.context(s, follow)["previous"] == dict(cards=CARDS)
    s["scopes"][s["current"]] = "changed"
    assert kit.context(s, follow)["previous"] == {}


def test_design_measure():
    from atlas import instruments

    def result(color):
        return instruments.measure("contrast_ratio", f"文字 #{color}，背景 #ffffff")

    assert result("000000")["value"] == "21.000"
    assert result("767676")["normal_aa"] is True
    assert result("777777")["normal_aa"] is False
    assert not instruments.candidates("文字 #000000，背景 #ffffff 叠加半透明层")
    assert not instruments.candidates("文字 #000000，背景 #ffffff 还有 #777777")


def test_pr_updated_during_read(monkeypatch):
    heads = iter(["a" * 40, "b" * 40])

    def fetch(c, path):
        if "files" in path:
            return []
        return dict(
            head=dict(sha=next(heads)), base=dict(sha="c" * 40), changed_files=0
        )

    monkeypatch.setattr(github_review, "fetch", fetch)
    assert public_sources.lookup("github", LINK) == []


def test_expired_and_restricted():
    assert kit.card_count("做成一张复习卡") == 1
    assert kit.card_count("第二张改成单选题") is None
    assert kit.card_count("给我两张卡") == 2
    assert not kit.requests("先别做复习卡，不要导出日历")
    body = kit.Export(kind="event", selected=[0], revision=1)
    with pytest.raises(ValueError):
        kit.export(dict(sessions=[dict(start=0)]), body, "test")
    with pytest.raises(ValueError):
        kit.arrange(
            kit.Schedule(sessions=[dict(title="练习")], use_routine=True), time.time()
        )
    with pytest.raises(ValueError):
        domain.Decision(action="teach", reply="好", kit={"cards": CARDS})
