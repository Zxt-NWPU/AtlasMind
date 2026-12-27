"""Node reading snapshots use only the existing public measurement projection."""

import json
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from atlas import api, domain, measurement_log, model, public_sources, retest
from test_api import core as core


def add_reading(state, turn_id, node, text, *, inline=False):
    if inline:
        entries = list(retest.paired(text).entries.values())
    else:
        entry = measurement_log.inspect("tuning", text)
        pair = measurement_log.prior(state, state["history"], entry, "请与上次复测", target=node)
        if pair:
            entry["comparison"] = pair
        entries = [entry]
    decision = domain.Decision(action="teach", reply="合成读数")
    decision._readings = dict(node=node, scope=state["scopes"][node], items=entries)
    domain.apply(state, domain.Turn(request_id=turn_id, revision=state["revision"],
                                    topic_node=node, text=text), decision, {})


def fixture_state():
    state = domain.blank()
    domain.install(state, domain.Plan(goal="调音", stage="练习", nodes=[
        dict(id="a", title="核对音准"), dict(id="b", title="核对音准"),
        dict(id="empty", title="空节点"),
    ]))
    add_reading(state, "a1", "a", "目标频率440 Hz，实测频率441 Hz")
    add_reading(state, "b1", "b", "目标频率440 Hz，实测频率443 Hz")
    add_reading(state, "a2", "a", "目标频率440 Hz，实测频率442 Hz")
    add_reading(state, "a3", "a", "第一次：目标频率440 Hz，实测频率441 Hz。第二次：目标频率440 Hz，实测频率444 Hz", inline=True)
    return state


def store(path, state):
    cid = path.rsplit("/", 1)[1]
    with api.db() as con:
        con.execute("UPDATE coaches SET state=? WHERE id=?", (json.dumps(state, ensure_ascii=False), cid))


def snapshot(path, state):
    store(path, state)
    return path + "/nodes/{}/readings"


def test_node_snapshots(core, monkeypatch):
    client, path = core
    state = fixture_state()
    url = snapshot(path, state)
    monkeypatch.setattr(model, "decide", lambda *_: pytest.fail("read called model"))
    monkeypatch.setattr(public_sources, "lookup", lambda *_: pytest.fail("read called network"))
    before = client.get(path).json()
    old_page = client.get(path + "/history?limit=1&before=2").json()
    assert old_page["items"][0]["id"] == "b1"
    result = client.get(url.format("a") + "?limit=3")
    assert result.status_code == 200, result.text
    data = result.json()
    assert set(data) == {"revision", "node", "items"}
    assert data["node"] == "a" and data["revision"] == state["revision"]
    assert [r["turn_id"] for r in data["items"]] == ["a3", "a2", "a1"]
    assert all(set(r) == {"turn_id", "readings"} for r in data["items"])
    assert data["items"][0]["readings"][0]["pair"]["previous_record"]
    assert data["items"][1]["readings"][0]["pair"]["previous"]
    assert [r["turn_id"] for r in client.get(url.format("b")).json()["items"]] == ["b1"]
    assert client.get(url.format("empty")).json()["items"] == []
    assert client.get(path).json() == before
    assert "_readings" not in result.text and '"scope"' not in result.text


def test_filter_before_limit_and_pair_visibility(core):
    client, path = core
    state = fixture_state()
    base = deepcopy(state["history"][-1])
    for i in range(110):
        row = deepcopy(base)
        row["id"] = f"hidden{i}"
        state["history"].append(row)
        state.setdefault("_evidence_visibility", {})[row["id"]] = {"all": {"action": "withdraw"}}
    state["_evidence_visibility"]["a1"] = {"all": {"action": "withdraw"}}
    url = snapshot(path, state)
    data = client.get(url.format("a") + "?limit=2").json()
    assert [r["turn_id"] for r in data["items"]] == ["a3", "a2"]
    assert "pair" in data["items"][0]["readings"][0]
    assert "pair" not in data["items"][1]["readings"][0]
    add_reading(state, "changed", "a", "目标频率441 Hz，实测频率444 Hz")
    store(path, state)
    last = client.get(url.format("a") + "?limit=1").json()["items"][0]
    assert last["turn_id"] == "changed" and "pair" not in last["readings"][0]


def test_visibility_and_bounds(core):
    client, path = core
    state = fixture_state()
    url = snapshot(path, state)
    assert client.get(url.format("missing")).status_code == 404
    assert client.get(url.format("a") + "?limit=0").status_code == 422
    assert client.get(url.format("a") + "?limit=11").status_code == 422
    other = TestClient(api.app)
    token = other.post("/api/auth/register", json={"name": "other", "password": "a-safe-example"}).json()["token"]
    other.headers["Authorization"] = "Bearer " + token
    assert other.get(url.format("a")).status_code == 404
    other_id = other.post("/api/coaches").json()["id"]
    assert client.get(f"/api/coaches/{other_id}/nodes/a/readings").status_code == 404
    state["scopes"]["a"] = "replacement"
    store(path, state)
    assert client.get(url.format("a")).json()["items"] == []
    assert client.get(url.format("b")).json()["items"][0]["turn_id"] == "b1"


@pytest.mark.parametrize("source", ["missing", "b1", "old_scope"])
def test_comparison_requires_a_visible_source_from_same_node(core, source):
    client, path = core
    state = fixture_state()
    row = next(r for r in state["history"] if r["id"] == "a2")
    if source == "old_scope":
        older = next(r for r in state["history"] if r["id"] == "a1")
        older["_readings"]["scope"] = "retired-scope"
    else:
        row["_readings"]["items"][0]["comparison"]["source"] = source
    url = snapshot(path, state)
    items = client.get(url.format("a") + "?limit=2").json()["items"]
    assert items[1]["turn_id"] == "a2"
    assert "pair" not in items[1]["readings"][0]
    assert items[1]["readings"][0]["value"]


def test_limit_counts_turns_and_revocation_propagates(core):
    client, path = core
    state = fixture_state()
    decision = domain.Decision(action="teach", reply="合成多项读数")
    decision._readings = dict(node="a", scope=state["scopes"]["a"], items=[
        measurement_log.inspect("tuning", "目标频率440 Hz，实测频率445 Hz"),
        measurement_log.inspect("speech_pace", "讲了120个词，用时60秒"),
    ])
    domain.apply(state, domain.Turn(request_id="multi", revision=state["revision"],
                                   topic_node="a", text="合成多项读数"), decision, {})
    state["history"][-1]["quote_id"] = "a1"
    state["_evidence_visibility"] = {"a1": {"all": {"action": "withdraw"}}}
    url = snapshot(path, state)
    assert client.get(url.format("a") + "?limit=1").json()["items"][0]["turn_id"] == "a3"
    del state["_evidence_visibility"]["a1"]
    store(path, state)
    items = client.get(url.format("a") + "?limit=1").json()["items"]
    assert len(items) == 1 and items[0]["turn_id"] == "multi"
    assert len(items[0]["readings"]) == 2
