import os
import time
from pathlib import Path
from runpy import run_path

from test_api import core as core
from test_teaching_engine import start, submit, turn


def test_first_check_rollup_excludes_withdrawn_sources(core):
    report = run_path(str(Path(__file__).parents[1] / "experiments/pilot_report.py"))["report"]
    c, _ = core
    path, s = start(c, "paper", "来一道百分点题")
    s = submit(c, path, s, "10个百分点", helped=True)
    origin = s["history"][-1]["id"]
    s = turn(c, path, s["revision"], "talk", text="换题独立复验")
    s = submit(c, path, s, "7个百分点")
    s = submit(c, path, s, "不变")
    db = os.environ["ATLAS_DB"]
    before = Path(db).read_bytes()
    stats = report(db, time.time())
    assert stats["independent_pass"] == stats["matched_first_checks"] == 1
    assert stats["assisted_chart_accounts"] == stats["checked_accounts"] == 1
    assert all(type(x) is int for x in stats.values())
    assert report(db, time.time()+8*86400)["active_accounts"] == 0
    assert Path(db).read_bytes() == before
    assert c.post(path+"/evidence/"+origin, json=dict(action="withdraw", revision=s["revision"])).is_success
    assert not report(db, time.time())["matched_first_checks"]
