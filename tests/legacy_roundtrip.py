"""Read and update a synthetic SQLite file across two installed source trees."""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def request_step(mode, location):
    from fastapi.testclient import TestClient

    from atlas import api, receipts

    os.environ["ATLAS_DB"] = str(location / "legacy.db")
    metadata = location / "synthetic-account.json"
    with TestClient(api.app) as client:
        login = client.post(
            "/api/auth/" + ("register" if mode == "seed" else "login"),
            json=dict(name="legacy_upgrade", password="synthetic-local-example"),
        )
        assert login.is_success
        client.headers["Authorization"] = "Bearer " + login.json()["token"]
        if mode == "seed":
            coach = client.post("/api/coaches", json={"guide": "uke"}).json()["id"]
            path = "/api/coaches/" + coach
            fixed = "rehearsal" in api.Turn.model_fields
            command = {"command": "interview"}
            if fixed:
                command = dict(
                    command="rehearse",
                    rehearsal={
                        "task": dict(
                            title="第一拍",
                            prompt="记录两次实际试做",
                            criteria=["连续四拍"],
                        )
                    },
                )
            response = client.post(
                path + "/turn", json=dict(revision=0, request_id="fixed", **command)
            )
            assert response.is_success
            old = response.json()
            with api.db() as con:
                assert receipts.claim(con, coach, "old_in_flight", "example", 0)
            metadata.write_text(
                json.dumps(dict(coach=coach, old=old["exercise"])), encoding="utf8"
            )
            return
        old = json.loads(metadata.read_text(encoding="utf8"))
        coach = old["coach"]
        path = "/api/coaches/" + coach
        state = client.get(path).json()
        assert state["exercise"] == old["old"] and state["history"][0]["id"] == "fixed"
        assert client.get(path + "/turns/old_in_flight").json()["status"] == "unknown"
        if mode == "upgrade":
            resume = client.get(path + "/resume").json()
            assert resume["exercise"] == old["old"] and resume["lesson_session"] is None
            changed = client.post(
                path + "/turn",
                json=dict(
                    revision=1, request_id="pause_after_upgrade", lesson_action="pause"
                ),
            )
            assert changed.is_success and changed.json()["lesson_session"]["kind"] == (
                "rehearsal" if old["old"].get("rehearsal") else "practice"
            )
        else:
            assert (
                state["revision"] == 2
                and state["history"][-1]["id"] == "pause_after_upgrade"
            )
        with api.db() as con:
            assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert con.execute("PRAGMA foreign_key_check").fetchall() == []


if __name__ == "__main__":
    if len(sys.argv) == 3:
        request_step(sys.argv[1], Path(sys.argv[2]))
    else:
        baseline = Path(sys.argv[1]).resolve()
        current = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as temp:
            for mode, source in (
                ("seed", baseline),
                ("upgrade", current),
                ("rollback", baseline),
                ("restart", current),
            ):
                subprocess.run(
                    [sys.executable, __file__, mode, temp],
                    cwd=source,
                    env=os.environ | {"PYTHONPATH": str(source / "services/coach")},
                    timeout=45,
                    check=True,
                )
                print(mode + " passed")
