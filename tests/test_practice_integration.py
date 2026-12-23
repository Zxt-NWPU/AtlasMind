from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy

from atlas import model, projects
from test_ability_launch import launch
from test_ability_projects import request
from test_adaptive import finish, opening, stream, turn
from test_api import core as core
from test_coach_continuity import change, clock, save_state
from test_discovery import add, other_client


def test_confirmation_and_launch_keep_active_question(core, monkeypatch):
    client, _ = core
    path = add(client, "uke")
    other = add(client, "pitch")
    reading = clock(monkeypatch)
    # First uke question is local. Opening another coach only uses this substitute.
    calls = stream(monkeypatch, opening)
    exercise = turn(client, path, 0)["exercise"]
    turn(client, other, 0)
    response = turn(client, path, 1, "talk", text="今天只有一分钟，这周先练换弦")
    offers = response["history"][-1]["adjustment_offers"]
    confirm = dict(revision=2, offer=offers[0]["id"], request_id="confirm")
    a = client.post(path + "/adjustment", json=confirm)
    assert a.is_success
    assert client.post(path + "/adjustment", json=confirm).json()["revision"] == 3
    wrong = client.post(path + "/adjustment", json=confirm | {"offer": offers[1]["id"]})
    assert wrong.json()["detail"]["code"] == "request_conflict"
    assert client.get(path + "/turns/confirm").json()["status"] == "completed"
    change(client, path, 3, offer=offers[1]["id"])
    items = client.get("/api/today?minutes=30").json()
    assert len(items) == 1
    item = items[0]
    chosen = path if item["coach"] == path.split("/")[-1] else other
    result = launch(client, chosen, item, rid="single")
    assert result.is_success and result.json()["response_type"] == "action"
    assert result.json()["kind"] == "warmup" and result.json()["minutes"] == 1
    result = launch(client, chosen, item, rid="single", response="记录第一步")
    assert result.is_success and result.json()["record"] == "single"
    assert (
        launch(client, chosen, item, rid="single", response="记录第一步").json()
        == result.json()
    )
    assert (
        launch(client, chosen, item, rid="single", response="改了").status_code == 409
    )
    assert (
        len(calls) == 1 and client.get(path).json()["exercise"]["id"] == exercise["id"]
    )
    latest = client.get("/api/today?minutes=30").json()[0]
    target = "/api/coaches/" + latest["coach"]
    reading.now += 86400
    assert (
        launch(client, target, latest, rid="expired").json()["detail"]["code"]
        == "launch_stale"
    )
    assert client.get(path).json()["exercise"]["id"] == exercise["id"]


def test_evidence_proof_is_revoked_without_rewinding_route(core, monkeypatch):
    client, _ = core
    path = add(client, "pitch")
    stream(monkeypatch, opening, finish(True))
    exercise = turn(client, path, 0)["exercise"]
    state = turn(
        client,
        path,
        1,
        "submit",
        text="只比较能观察到的困难",
        exercise_id=exercise["id"],
        wrap=True,
    )
    done = state["done"][0]
    source = state["history"][-1]["id"]
    assert state["mastery"][done] == {"status": "proven", "source": source}
    url = path + "/evidence/" + source
    params = dict(node=done, scope=state["scopes"][done], revision=2)
    assert client.get(url + "/reference", params=params).is_success
    changed = client.post(url, json=dict(revision=2, action="withdraw"))
    assert changed.is_success
    now = client.get(path).json()
    assert now["done"] == state["done"] and now["current"] == state["current"]
    assert now["mastery"][done] == {"status": "recheck"}
    assert (
        client.get(url + "/reference", params=params | {"revision": 3}).status_code
        == 404
    )
    assert client.get(url).json()["response"] == "只比较能观察到的困难"
    assert client.get(url).json()["reference"] == {
        "status": "withdrawn",
        "quotable": False,
    }
    assert other_client().get(url).status_code == 404


def accepted_without_question(client, path, monkeypatch, topic="pitch"):
    utterance = {"pitch": "我想试一次完整答辩", "paper": "我想试一次完整读图"}[topic]
    turn(client, path, 0, "talk", text=utterance)
    save_state(path, lambda s: s.update(done=[s["route"][0]], current=s["route"][1]))
    item = request(
        client, path + "/projects", revision=1, offer="r0", request_id="begin"
    )["project"]
    url = path + "/projects/" + item["id"]
    marks = [
        dict(criterion=i, result="met", quote="合成原稿", note="逐项核对本稿")
        for i in range(2)
    ]
    monkeypatch.setattr(
        model,
        "grade_project",
        lambda *_: projects.Feedback(marks=marks, next_step="换一次情境"),
    )
    item = request(
        client,
        url,
        revision=2,
        version=0,
        action="submit",
        request_id="draft1",
        text="合成原稿",
    )
    assert item["project"]["status"] == "submitted"
    assert item["project"]["transfer_state"] == "needs_question"
    return url, item


def test_legacy_accepted_draft_gets_single_local_transfer(core, monkeypatch):
    client, _ = core
    path = add(client, "pitch")
    url, before = accepted_without_question(client, path, monkeypatch)
    frozen = deepcopy(before["project"]["submissions"])

    def no_model(*_):
        raise AssertionError("准备已有复验题不调用模型")

    monkeypatch.setattr(model, "grade_project", no_model)
    monkeypatch.setattr(model, "project_question", no_model)
    refusal = client.post(
        url,
        json=dict(
            revision=3,
            version=1,
            action="transfer",
            request_id="premature",
            parent="draft1",
            text="新场景",
        ),
    )
    assert refusal.json()["detail"]["code"] == "transfer_question_required"
    body = dict(
        revision=3,
        version=1,
        action="prepare_transfer",
        request_id="prep",
        parent="draft1",
    )
    with ThreadPoolExecutor(2) as pool:
        replies = list(pool.map(lambda _: client.post(url, json=body), range(2)))
    assert any(r.is_success for r in replies) and all(
        r.status_code in (200, 409) for r in replies
    )
    after = client.get(url).json()
    assert (
        after["project"]["version"] == 2
        and after["project"]["transfer_state"] == "ready"
    )
    assert after["project"]["submissions"] == frozen
    assert client.get(url + "/requests/prep").json()["status"] == "completed"
    assert (
        client.get("/api/week").json()["project_reviews"][0]["project"]
        == after["project"]["id"]
    )


def test_model_can_supply_replacement_after_invalid_question(core, monkeypatch):
    client, _ = core
    path = add(client, "paper")
    url, before = accepted_without_question(client, path, monkeypatch, "paper")

    # A personalized project has no authored fallback.
    def customize(state):
        project = state["_projects"][before["project"]["id"]]
        project["spec"]["scenario"] = "只比较各站点抽样范围。"

    save_state(path, customize)
    body = dict(
        revision=3,
        version=1,
        action="prepare_transfer",
        request_id="prep",
        parent="draft1",
    )
    monkeypatch.setattr(
        model,
        "project_question",
        lambda *args: projects.TransferPrompt(
            question="参考答案就在题里吗？", criterion=0
        ),
    )
    assert client.post(url, json=body).status_code == 422
    assert client.get(url).json()["project"]["transfer_state"] == "needs_question"
    monkeypatch.setattr(
        model,
        "project_question",
        lambda *args: projects.TransferPrompt(
            question="另一张图的各站点覆盖期不同，哪些数据需要重新核对？", criterion=1
        ),
    )
    item = request(client, url, **body)
    assert (
        item["project"]["transfer"]["criterion"] == 1
        and item["project"]["version"] == 2
    )


def test_reference_launch_contract(core, monkeypatch):
    import json
    import os
    from pathlib import Path

    from atlas import appointments
    from test_rhythm import due, schedule, tick

    client, _ = core
    path = add(client, "pitch")
    reading = clock(monkeypatch)
    monkeypatch.setattr(
        appointments, "time", reading.__class__(time=lambda: reading.now)
    )
    outputs = {}

    def capture(name, item=None, **extra):
        if item is None:
            item = client.get("/api/today?minutes=30").json()[0]
        response = launch(client, path, item, rid="sample_" + name, **extra)
        body = response.json()
        assert response.is_success or name == "expired", body
        fields = (
            "response_type",
            "launch_kind",
            "kind",
            "revision",
            "minutes",
            "node",
            "lesson",
            "prompt",
            "record",
            "exercise",
            "detail",
        )
        outputs[name] = {
            "request": dict(
                launch=item["launch"],
                revision=item["revision"],
                request_id="sample_" + name,
                **extra,
            ),
            "status": response.status_code,
            "response": {k: body[k] for k in fields if k in body},
        }
        return body

    assert capture("lesson")["lesson"]["steps"]
    question = "换成社区图书馆，你能指出谁在哪里卡住了吗？"
    end = finish(True)
    end["adjustment"]["revisit"] = question
    calls = stream(monkeypatch, opening, end, opening, opening)
    original = turn(client, path, 0)["exercise"]
    assert capture("resume")["exercise"]["id"] == original["id"]
    offer = turn(client, path, 1, "talk", text="今天只有一分钟")["history"][-1]
    outputs["offers"] = offer["adjustment_offers"]
    change(client, path, 2, offer="r1")
    capture("warmup")
    capture("warmup_write", response="先确定一个使用者")
    item = client.get("/api/today?minutes=30").json()[0]
    reading.now += 86400
    assert capture("expired", item)["detail"]["code"] == "launch_stale"

    state = turn(
        client,
        path,
        4,
        "submit",
        text="借书新生看不到预约入口",
        exercise_id=original["id"],
        wrap=True,
    )
    schedule(client, path, 5)
    reading.now = due() + 86400 * 7
    tick(reading.now)
    letter = client.get(path).json()["letter"]
    response = capture("letter", letter | {"revision": 6})
    assert response["exercise"]["prompt"] == question
    assert len(calls) == 2 and response["current"] == state["current"]

    # Start a due review from the same course without consuming the new frozen question.
    save_state(path, lambda s: s.update(exercise=None))
    result = capture("review")
    assert result["exercise"]["review"] and result["current"] == state["current"]

    path = add(client, "uke")
    offer = turn(client, path, 0, "talk", text="这周先练换弦")["history"][-1][
        "adjustment_offers"
    ][0]
    save_state(
        path, lambda s: s.update(done=["uke_1"], skipped=["uke_2"], current="uke_3")
    )
    change(client, path, 1, offer=offer["id"])
    item = next(
        row
        for row in client.get("/api/today?minutes=30").json()
        if row["coach"] == path.split("/")[-1]
    )
    assert item["launch"]["kind"] == "practice"
    assert capture("practice", item)["exercise"]["node"] == item["node"]
    if destination := os.getenv("ATLAS_CONTRACT_SAMPLE"):
        Path(destination).write_text(
            json.dumps(outputs, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
        )
