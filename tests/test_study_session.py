import json

from atlas import api, model
from test_adaptive import data, finish, more, opening, stream, turn
from test_api import core as core
from test_coach_continuity import clock, save_state
from test_discovery import add, other_client
from test_practice_integration import accepted_without_question


def test_short_lesson_pauses_and_resumes_original_with_help(core, monkeypatch):
    client, _ = core
    path = add(client, "pitch")
    reading = clock(monkeypatch)
    calls = stream(
        monkeypatch,
        opening,
        {"clue": "留意你说的对象。"},
        {"clue": "指出他在哪里做这个动作。"},
        more,
        finish(True),
    )
    ex = turn(client, path, 0)["exercise"]
    initial = turn(client, path, 1, "talk", lesson_action="start", lesson_criterion=1)
    assert initial["lesson_session"]["task"] == ex["id"]
    hint = turn(client, path, 2, "hint", exercise_id=ex["id"], hint_level=1)
    assert hint["lesson_session"]["helped"]
    turn(client, path, 3, "hint", exercise_id=ex["id"], hint_level=2)
    second = turn(client, path, 4, "submit", exercise_id=ex["id"], text="大家都需要")
    next_ex = second["exercise"]
    assert second["lesson_session"]["task"] == ex["id"]
    assert second["lesson_session"]["exercise"] == next_ex["id"] != ex["id"]
    prompt = data(calls[-1])
    assert prompt["answer"] == "大家都需要" and prompt["lesson_focus"]["criterion"] == 1
    paused = turn(client, path, 5, "talk", text="今天先到这里。")
    assert paused["lesson_session"]["status"] == "paused"
    assert paused["lesson_session"]["helped"] and paused["lesson_session"]["turns"] == 1
    assert turn(client, path, 5, "talk", text="今天先到这里。") == paused
    reading.now += 86400
    back = client.get(path + "/resume").json()
    assert "history" not in back and back["lesson_session"]["status"] == "paused"
    assert (
        back["exercise"] == next_ex
        and back["exercise"]["path"][0]["answer"] == "大家都需要"
    )
    active = turn(client, path, 6, "talk", text="继续昨天那一步")
    assert active["lesson_session"]["status"] == "active"
    assert active["exercise"] == next_ex and len(calls) == 4
    done = turn(
        client,
        path,
        7,
        "submit",
        exercise_id=next_ex["id"],
        text="借书新生找不到预约入口",
        wrap=True,
    )
    assert done["lesson_session"]["status"] == "complete"
    assert done["lesson_session"]["outcome"] == "assisted" and done["done"] == []
    assert len(calls) == 5
    assert other_client().get(path + "/resume").status_code == 404


def test_control_text_in_quote_uses_regular_dialogue_and_stop_preserves_task(
    core, monkeypatch
):
    client, _ = core
    path = add(client, "uke")
    ex = turn(client, path, 0)["exercise"]
    turn(client, path, 1, "talk", lesson_action="start")
    seen = []

    def decide(_s, t, *_args):
        from atlas.domain import Decision

        seen.append(t.quote_id)
        return Decision(action="teach", reply="这是引文中的一句话。"), []

    monkeypatch.setattr(model, "decide", decide)
    turn(client, path, 2, "talk", text="今天先到这里", quote_id="r0")
    assert seen == ["r0"]
    stopped = turn(client, path, 3, "talk", lesson_action="stop")
    assert (
        stopped["exercise"] == ex and stopped["lesson_session"]["status"] == "stopped"
    )
    assert stopped["done"] == []


def test_project_correction_preserves_grade_and_updates_next_step(core, monkeypatch):
    client, _ = core
    path = add(client, "pitch")
    url, before = accepted_without_question(client, path, monkeypatch)
    standard = before["project"]["spec"]["criteria"][1]
    response = client.post(
        url + "/submissions/draft1/correction",
        json=dict(revision=3, version=1, criterion=1, note="我指的是借书的新生"),
    )
    assert response.is_success, response.text
    item = response.json()["project"]
    original = before["project"]["submissions"][0]
    row = item["submissions"][0]
    assert row["feedback"] == original["feedback"] and row["text"] == original["text"]
    assert item["transfer_state"] == "needs_revision"
    advice = client.get("/api/week").json()["project_practice"][0]
    assert advice["strategy"] == "clarify" and advice["standard"] == standard["text"]
    assert (
        advice["user_correction"] == "我指的是借书的新生" and "evidence" not in advice
    )
    assert other_client().get(url).status_code == 404


def test_history_cursor_keeps_oldest_answer_across_append(core):
    client, _ = core
    path = add(client, "uke")
    ex = turn(client, path, 0)["exercise"]

    def seed(state):
        original = dict(
            id="earliest",
            command="submit",
            user="最早的独立作答",
            reply="历史评语",
            outcome="retry",
            at=1797920000,
            node=ex["node"],
            scope=state["scopes"][ex["node"]],
        )
        state["history"] = [original] + [
            dict(
                id=f"history{i}",
                user="合成历史" * 125,
                reply="合成私教回复",
                command="talk",
            )
            for i in range(1, 5000)
        ]

    save_state(path, seed)
    old = client.get(path)
    recovery = client.get(path + "/resume")
    assert recovery.json()["exercise"] == old.json()["exercise"]
    assert recovery.json()["history_count"] == 5000 and len(recovery.content) < 2000
    first = client.get(path + "/history?limit=100").json()
    assert first["before"] == 4900 and first["items"][-1]["id"] == "history4999"
    save_state(path, lambda s: s["history"].append(dict(id="latest", command="talk")))
    ids = [row["id"] for row in first["items"]]
    cursor = first["before"]
    while cursor is not None:
        page = client.get(
            path + "/history", params=dict(before=cursor, limit=100)
        ).json()
        ids = [row["id"] for row in page["items"]] + ids
        cursor = page["before"]
    assert len(ids) == len(set(ids)) == 5000 and ids[0] == "earliest"
    assert (
        client.get(path + "/evidence/earliest").json()["response"] == "最早的独立作答"
    )
    with api.db() as con:
        row = con.execute(
            "SELECT state FROM coaches WHERE id=?", (path.split("/")[-1],)
        ).fetchone()
        assert json.loads(row[0])["history"][-1]["id"] == "latest"
