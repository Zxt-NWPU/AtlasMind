"""Account-scoped recovery of self-created coaches, independent of model turns."""
from concurrent.futures import ThreadPoolExecutor

from test_api import core as core
from test_discovery import other_client

CREATE = "/api/coaches"
REQUEST = {"request_id": "first_attempt"}
LOOKUP = "/api/coach-creations/first_attempt"


def test_creation_receipt_is_atomic_and_scoped(core):
    client, _ = core
    other = other_client()
    assert client.get(LOOKUP).status_code == 404
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: client.post(CREATE, json=REQUEST), range(4)))
    assert all(r.status_code == 200 for r in results)
    assert len({r.json()["id"] for r in results}) == 1
    assert len(client.get(CREATE).json()["coaches"]) == 2  # fixture plus one new coach
    assert client.get(LOOKUP).json() == results[0].json()
    assert other.get(LOOKUP).status_code == 404
    assert other.post(CREATE, json=REQUEST).json() != results[0].json()
    assert client.post(CREATE, json={**REQUEST, "guide": "pitch"}).status_code == 422
    assert client.post(CREATE, json={}).json() != results[0].json()


def test_replaying_a_creation_does_not_resurrect_a_removed_coach(core):
    client, _ = core
    result = client.post(CREATE, json=REQUEST).json()
    path = CREATE + "/" + result["id"] + "/manage"
    for revision, action in enumerate(("trash", "restore", "trash", "purge")):
        assert client.post(path, json={"revision": revision, "action": action}).is_success
        if action == "restore":
            assert client.get(LOOKUP).json() == result
            assert client.post(CREATE, json=REQUEST).json() == result
        else:
            assert client.get(LOOKUP).status_code == 409
            assert client.post(CREATE, json=REQUEST).status_code == 409
            assert len(client.get(CREATE).json()["coaches"]) == 1
