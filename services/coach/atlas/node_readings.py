"""Read-only, node-scoped projection of existing measurement results."""

from . import evidence, measurement_log


def snapshot(state, node, limit):
    """Return None for an unavailable node. Limit counts turns, not measurements."""
    if not state.get("plan") or node not in state.get("route", []):
        return None
    if not any(n["id"] == node for n in state["plan"]["nodes"]):
        return None
    scope = state.get("scopes", {}).get(node)
    result = dict(revision=state["revision"], node=node, items=[])
    if not scope:
        return result

    hidden = evidence.unavailable_sources(state)
    history = state.get("history", [])
    rows = {r["id"]: r for r in history if r.get("id")}

    def matches(row):
        log = (row or {}).get("_readings") or {}
        return log.get("node") == node and log.get("scope") == scope

    for row in reversed(history):
        if not row.get("id") or row["id"] in hidden or not matches(row):
            continue
        public = measurement_log.visible(state, row, hidden)
        if not public:
            continue
        # A comparison within the same turn has no source ID. Cross-turn
        # comparisons require an available source from this same node and scope.
        for item, entry in zip(public, row["_readings"]["items"]):
            comparison = entry.get("comparison") or {}
            source = comparison.get("source")
            if source is not None:
                older = rows.get(source)
                if source in hidden or not matches(older) or not any(
                    x.get("key") == entry.get("key")
                    for x in older["_readings"].get("items", [])
                ):
                    item.pop("pair", None)
        result["items"].append(dict(turn_id=row["id"], readings=public))
        if len(result["items"]) == limit:
            break
    return result
