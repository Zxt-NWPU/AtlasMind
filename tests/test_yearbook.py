from datetime import datetime

from fastapi.testclient import TestClient

from atlas.api import app, history_view
from atlas.club import ZONE
from atlas.yearbook import personal_report
from test_api import core as core
from test_teaching_engine import start, submit


def ts(value):
    return datetime.fromisoformat(value).replace(tzinfo=ZONE).timestamp()


def test_display_is_separate_from_login_and_coaching(core):
    c, _ = core
    before = c.get("/api/coaches").json()
    data = dict(
        display="小满 🎨",
        motto="每天画一张",
        theme="sunset",
        emblem="plane",
        revision=0,
    )
    saved = c.post("/api/learner-card", json=data).json()
    assert saved == dict(data, revision=1)
    assert c.post("/api/learner-card", json=data).status_code == 409
    after = c.get("/api/coaches").json()
    assert after["name"] == before["name"] == "demo"
    assert after["profile"] == before["profile"]
    assert after["learner_card"] == saved
    assert (
        c.post("/api/learner-card", json={**saved, "owner": "test"}).status_code == 422
    )
    assert (
        c.post("/api/learner-card", json={**saved, "theme": "url(x)"}).status_code
        == 422
    )
    assert (
        c.post("/api/learner-card", json={**saved, "display": "一" * 21}).status_code
        == 422
    )
    other = TestClient(app)
    assert other.get("/api/yearbook").status_code == 401
    assert other.post("/api/learner-card", json=data).status_code == 401
    token = other.post(
        "/api/auth/register", json=dict(name="另一个人", password="testing-39")
    ).json()["token"]
    other.headers["Authorization"] = "Bearer " + token
    assert not other.get("/api/coaches").json()["learner_card"]["display"]


def test_yearbook_dates_evidence_and_counts():
    def row(key, when, **kw):
        return dict(
            id=key,
            at=ts(when),
            command="talk",
            user="不应泄露",
            node="n",
            scope="s",
            **kw,
        )

    state = dict(
        scopes={"n": "s"},
        _evidence_visibility={"revoked": ["all"]},
        history=[
            row("old", "2023-12-31 23:59"),
            row("a", "2024-01-01 00:00", outcome="pass"),
            row("b", "2024-01-01 20:00", outcome="assisted"),
            row("c", "2024-02-28 18:00", artifact={"title": "私密"}),
            row("d", "2024-02-29 00:10"),
            row("e", "2024-03-01 23:10", outcome="retry"),
            row("revoked", "2024-03-02 10:00", outcome="pass"),
            row("child", "2024-03-03 12:00", quote_id="revoked"),
            row(
                "fixed",
                "2024-03-04 10:00",
                outcome="assisted",
                exercise={"rehearsal": True},
            ),
            {**row("stale", "2024-03-05 08:00", outcome="pass"), "scope": "gone"},
            row("future", "2024-12-31 23:59"),
        ],
    )
    other = dict(scopes={}, history=[row("f", "2024-01-01 20:00")])
    report = personal_report([("a", state), ("b", other)], 2024, ts("2024-06-01 10:00"))
    assert report["years"] == [2024, 2023]
    assert report["months"][0] == dict(days=1, practice=2, assisted=1, works=0)
    assert report["days"] == 4 and report["longest"] == 3 and report["coaches"] == 2
    assert report["practice"] == 3 and report["works"] == 1
    assert report["first"] == "2024-01-01" and report["last"] == "2024-03-01"
    assert "私密" not in str(report) and "泄露" not in str(report)


def test_unavailable_artifact_is_excluded_from_sharing_and_yearbook():
    state = dict(
        scopes={},
        _evidence_visibility={"old": ["all"]},
        history=[
            dict(id="old", at=ts("2024-01-01 12:00")),
            dict(
                id="generated",
                at=ts("2024-01-01 12:05"),
                quote_id="old",
                artifact={"title": "私密"},
            ),
            dict(
                id="independent", at=ts("2024-01-01 12:10"), artifact={"title": "公开"}
            ),
        ],
    )
    now = ts("2024-02-01 12:00")
    rows = history_view(state, state["history"], now)
    assert rows[1]["share_blocked"]
    assert "share_blocked" not in rows[2]
    assert personal_report([("x", state)], 2024, now)["works"] == 1


def test_yearbook_current_account_only(core):
    c, _ = core
    assert not c.get("/api/yearbook").json()["days"]
    path, s = start(c, "paper", "来一道百分点题")
    submit(c, path, s, "10个百分点")
    res = c.get("/api/yearbook")
    assert res.headers["cache-control"] == "no-store"
    assert res.json()["practice"] == 1
    month = res.json()["last"][:7]
    rows = c.get("/api/journal", params={"period": month}).json()
    assert len([row for row in rows if row["outcome"]]) == 1
    assert not c.get("/api/journal?period=1970-01").json()
    assert c.get("/api/journal?period=2025-13").status_code == 422
    assert c.get("/api/yearbook?year=9999").status_code == 422
    token = c.post(
        "/api/auth/register", json=dict(name="新同学", password="demo-pass")
    ).json()["token"]
    assert not c.get(
        "/api/yearbook", headers={"Authorization": "Bearer " + token}
    ).json()["days"]
