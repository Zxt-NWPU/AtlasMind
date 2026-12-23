"""Read long-term observations from actual assessments, scoped to this coach and route."""

from .review import queue, day
from datetime import timedelta


def observations(state):
    scopes = state.get("scopes", {})
    nodes = {n["id"]: n for n in (state.get("plan") or {}).get("nodes", [])}
    records = {}
    for r in state.get("history", []):
        key = r.get("node")
        if (
            not r.get("outcome")
            or key not in nodes
            or not r.get("scope")
            or r["scope"] != scopes.get(key)
        ):
            continue
        rec = records.setdefault(
            key,
            dict(
                node=key,
                title=nodes[key]["title"],
                tries=0,
                independent=0,
                helped=0,
                misses=0,
                gaps={},
                resolved=[],
            ),
        )
        result = r["outcome"]
        rec.update(last=r.get("at", 0), source=r.get("id"), result=result)
        rec["tries"] += 1
        rec["independent"] += int(result == "pass")
        rec["misses"] += int(result == "retry")
        rec["helped"] += int(bool(r.get("helped") or result == "assisted"))
        for mark in r.get("marks", []):
            title = mark["title"]
            if mark["result"] == "met":
                if result == "pass" and rec["gaps"].pop(title, None):
                    rec["resolved"] = [
                        title,
                        *[v for v in rec["resolved"] if v != title],
                    ][:3]
                continue
            prior = rec["gaps"].get(title)
            rec["resolved"] = [v for v in rec["resolved"] if v != title]
            rec["gaps"][title] = dict(
                title=title,
                reason=mark["reason"],
                count=(prior or {}).get("count", 0) + 1,
                source=r["id"],
                at=r.get("at", 0),
            )
        rec["next_step"] = (r.get("adjustment") or {}).get("next_step")
    for rec in records.values():
        rec["gaps"] = sorted(
            rec["gaps"].values(), key=lambda g: (-g["count"], -g["at"])
        )[:4]
    return records


def recall(state, target):
    records = observations(state)
    nodes = {n["id"]: n for n in (state.get("plan") or {}).get("nodes", [])}
    keys = [target, *nodes.get(target, {}).get("requires", [])]
    # Prefer current evidence and related prerequisites before other recurring gaps.
    ordered = sorted(
        records.values(),
        key=lambda r: (
            r["node"] != target,
            r["node"] not in keys,
            not r["gaps"],
            -r["last"],
        ),
    )
    sources = {r.get("id"): r for r in state["history"] if r.get("outcome")}

    def example(g):
        row = sources.get(g["source"], {})
        return dict(
            title=g["title"],
            count=g["count"],
            reason=g["reason"],
            last_response=(
                row.get("user") or (row.get("media") or {}).get("transcript") or ""
            )[:240],
        )

    selected = []
    for rec in ordered:
        if rec["node"] not in keys and not rec["gaps"]:
            continue
        selected.append(
            {
                **rec,
                "gaps": [example(g) for g in rec["gaps"][:2]],
            }
        )
        if len(selected) == 4:
            break
    return dict(remember=state.get("remember", ""), practice=selected)


def reviews(state, now):
    records = observations(state)
    result = queue(state, now)
    for item in result:
        rec = records[item["node"]]
        gap = next(iter(rec["gaps"]), None)
        item.update(
            focus=gap["title"] if gap else None,
            source=gap["source"] if gap else rec["source"],
            repeats=gap["count"] if gap else 0,
        )
        # A later success on a different criterion does not settle an outstanding gap.
        if gap and item["result"] == "pass":
            item["days"] = min(item["days"], (day(rec["last"]) - day(now)).days + 1)
            item["interval"] = min(item["interval"], 1)
    return sorted(
        result, key=lambda r: (r["days"] > 0, not r["focus"], -r["repeats"], r["days"])
    )


def calendar(states, now):
    """Only place known reviews; never assume a future exercise has been passed."""
    slots = []
    for cid, state in states:
        for item in reviews(state, now):
            delay = max(item["days"], 0)
            if delay > 7:
                continue
            slots.append(
                dict(
                    coach=cid,
                    name=state["name"],
                    revision=state["revision"],
                    date=str(day(now) + timedelta(days=delay)),
                    **item,
                )
            )
    return sorted(slots, key=lambda r: (r["date"], -r["repeats"], r["days"]))
