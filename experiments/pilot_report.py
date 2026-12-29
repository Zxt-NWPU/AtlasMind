"""On-demand read-only pilot counts. Never emit identities or lesson content."""
import argparse
import json
from contextlib import closing
from pathlib import Path
import sqlite3
import time

from atlas.evidence import unavailable_sources


def report(path, now, days=7):
    start = now - days * 86400
    active, practiced, assisted, checked, passed = (set() for _ in range(5))
    matched, first_pass, with_help, incorrect = 0, 0, 0, 0
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)) as con:
        con.execute("PRAGMA query_only=ON")
        con.execute("BEGIN")
        accounts = con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        for owner, raw in con.execute("SELECT owner,state FROM coaches WHERE updated>=?", (start,)):
            state = json.loads(raw)
            hidden = unavailable_sources(state)
            pool = set()
            for row in state["history"]:
                if row.get("id") in hidden or not start <= (row.get("at") or 0) <= now:
                    continue
                active.add(owner)
                result = row.get("skill_result")
                if not result:
                    continue
                practiced.add(owner)
                if result.get("case") not in ("points", "relative"):
                    continue
                if result.get("transfer"):
                    origin = row.get("_transfer_from")
                    if origin not in pool:
                        continue
                    pool.remove(origin)
                    checked.add(owner)
                    matched += 1
                    if row.get("helped") or row.get("outcome") == "assisted":
                        with_help += 1
                    elif row.get("outcome") == "pass":
                        passed.add(owner)
                        first_pass += 1
                    else:
                        incorrect += 1
                elif row.get("outcome") == "assisted":
                    pool.add(row["id"])
                    assisted.add(owner)
    return dict(days=days, accounts=accounts, active_accounts=len(active),
                case_accounts=len(practiced), assisted_chart_accounts=len(assisted),
                checked_accounts=len(checked), independently_passed_accounts=len(passed),
                matched_first_checks=matched, independent_pass=first_pass,
                help_used=with_help, not_passed_without_help=incorrect)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--days", type=int, choices=(1, 7, 14, 30), default=7)
    args = parser.parse_args()
    print(json.dumps(report(args.db, time.time(), args.days), indent=2))
