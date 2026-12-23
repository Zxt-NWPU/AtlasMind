"""Read long-term observations from actual assessments, scoped to this coach and route."""

from datetime import timedelta
from .domain import criterion_ids
from .review import attempts, outcome, queue, day


def marked_criteria(row, node):
    declared = criterion_ids(node)
    exact = {title: key for key, title in declared.items()}
    original = row.get("exercise") or {}
    titles = original.get("criteria", [])
    ids = original.get("criterion_ids") or []
    marks = row.get("marks", [])
    for index, mark in enumerate(marks):
        index = mark.get("_criterion_index", index)
        title = mark["title"]
        key = (
            ids[index]
            if index < len(ids) and index < len(titles) and titles[index] == title
            else None
        )
        key = key if key in declared else exact.get(title)
        if key:
            yield ("id", key), declared[key], mark
        elif titles.count(title) > 1 or sum(m["title"] == title for m in marks) > 1:
            yield ("row", row.get("id") or id(row), index), title, mark
        else:
            yield ("text", title), title, mark


def _records(state, target=None, *, include_diagnostics=True):
    nodes = {n["id"]: n for n in (state.get("plan") or {}).get("nodes", [])}
    records = {}
    for r in attempts(state, target):
        if not include_diagnostics and r.get("diagnostic"):
            continue
        key = r["node"]
        if key not in nodes:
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
                resolved={},
            ),
        )
        result = outcome(r)
        rec.update(last=r.get("at", 0), source=r.get("id"), result=result)
        rec["tries"] += 1
        rec["independent"] += int(result == "pass")
        rec["misses"] += int(result == "retry")
        rec["helped"] += int(bool(r.get("helped") or result == "assisted"))
        for criterion, title, mark in marked_criteria(r, nodes[key]):
            if mark["result"] == "met":
                if (
                    result != "assisted"
                    and not r.get("helped")
                    and not r.get("diagnostic")
                    and rec["gaps"].pop(criterion, None)
                ):
                    rec["resolved"][criterion] = title
                continue
            prior = rec["gaps"].get(criterion)
            rec["resolved"].pop(criterion, None)
            rec["gaps"][criterion] = dict(
                title=title,
                reason=mark["reason"],
                count=(prior or {}).get("count", 0) + 1,
                source=r.get("id"),
                at=r.get("at", 0),
            )
        rec["next_step"] = (r.get("adjustment") or {}).get("next_step")
    return records


def remaining_required_criterion(state, row):
    node = next(n for n in state["plan"]["nodes"] if n["id"] == row["node"])
    if not criterion_ids(node):
        return None
    previous = _records(state, row["node"], include_diagnostics=False).get(
        row["node"], {}
    )
    met = {
        key for key, _, mark in marked_criteria(row, node) if mark["result"] == "met"
    }
    return next(
        (
            gap["title"]
            for key, gap in previous.get("gaps", {}).items()
            if key[0] == "id" and key not in met
        ),
        None,
    )


def observations(state):
    records = _records(state)
    for rec in records.values():
        rec["gaps"] = sorted(
            rec["gaps"].values(), key=lambda g: (-g["count"], -g["at"])
        )[:4]
        rec["resolved"] = list(reversed(rec["resolved"].values()))[:3]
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
    sources = {(r["node"], r["id"]): r for r in attempts(state) if r.get("id")}

    def example(rec, g):
        row = sources.get((rec["node"], g["source"]), {})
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
                "gaps": [example(rec, g) for g in rec["gaps"][:2]],
            }
        )
        if len(selected) == 4:
            break
    return dict(remember=state.get("remember", ""), practice=selected)


def basis(reason, source=None, gap=None):
    value = {"reason": reason}
    if source:
        value["source"] = source
    if gap:
        value.update(criterion=gap["title"], count=gap["count"])
    return value


def reviews(state, now, records=None):
    if records is None:
        records = observations(state)
    result = queue(state, now)
    for item in result:
        rec = records[item["node"]]
        gap = next(iter(rec["gaps"]), None)
        item.update(
            focus=gap["title"] if gap else None,
            source=gap["source"] if gap else rec["source"],
            repeats=gap["count"] if gap else 0,
            basis=basis(
                "repeat_gap"
                if gap and gap["count"] >= 2
                else "assisted"
                if item["result"] == "assisted"
                else "due",
                gap["source"] if gap else rec["source"],
                gap,
            ),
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
