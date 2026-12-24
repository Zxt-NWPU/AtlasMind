"""Compare same synthetic histories with legacy and incremental HTTP reads."""

import json
import os
import sys
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from fastapi.testclient import TestClient

from atlas import api


def timed(client, route):
    elapsed = []
    for _ in range(7):
        start = perf_counter()
        response = client.get(route)
        elapsed.append((perf_counter() - start) * 1000)
    return response, dict(bytes=len(response.content), p50_ms=round(median(elapsed), 2))


def collect(client, path, coach, count):
    with api.db() as con:
        state = api.read(con, "benchmark", coach)
        scope = state["scopes"][state["current"]]
        state["history"] = [
            dict(
                id=f"history{i}",
                command="talk",
                user="合成训练文本" * 100,
                reply="这里是一段合成反馈" * 40,
                at=1797920000,
            )
            for i in range(count)
        ]
        state["history"][0].update(
            command="submit", outcome="retry", node=state["current"], scope=scope
        )
        con.execute("UPDATE coaches SET state=? WHERE id=?", (api.packed(state), coach))
    response, whole = timed(client, path)
    assert len(response.json()["history"]) == count
    _, detail = timed(client, path + "/evidence/history0")
    result = dict(rows=count, full=whole, oldest_evidence=detail)
    response, resume = timed(client, path + "/resume")
    if response.is_success:
        assert response.json()["history_count"] == count
        response, latest = timed(client, path + "/history?limit=20")
        assert response.json()["items"][-1]["id"] == f"history{count - 1}"
        cursor, pages = response.json()["before"], 1
        started = perf_counter()
        while cursor:
            response = client.get(
                path + "/history", params={"limit": 100, "before": cursor}
            )
            assert response.is_success
            cursor = response.json()["before"]
            pages += 1
        assert response.json()["items"][0]["id"] == "history0"
        result.update(
            resume=resume,
            latest_20=latest,
            scroll_pages=pages,
            scroll_ms=round((perf_counter() - started) * 1000, 2),
        )
    return result


if __name__ == "__main__":
    with TemporaryDirectory() as workspace:
        os.environ["ATLAS_DB"] = str(Path(workspace) / "benchmark.db")
        with TestClient(api.app) as client:
            login = client.post(
                "/api/auth/register",
                json={"name": "benchmark", "password": "non-secret-example"},
            )
            client.headers["Authorization"] = "Bearer " + login.json()["token"]
            coach = client.post("/api/coaches", json={"guide": "uke"}).json()["id"]
            output = [
                collect(client, "/api/coaches/" + coach, coach, count)
                for count in (100, 1000, 5000)
            ]
        sys.stdout.write(json.dumps(output, indent=2) + "\n")
