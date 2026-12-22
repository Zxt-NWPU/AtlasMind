"""Objective grading against a server-side key, adapted from SkillsMap's rule checks."""

OBJECTIVE_KINDS = frozenset({"choice", "multiple", "order", "diagnose"})


def validate_picks(kind: str, item_count: int, picks: list[int]) -> None:
    if (
        not picks
        or len(picks) != len(set(picks))
        or any(i < 0 or i >= item_count for i in picks)
    ):
        raise ValueError("请检查选项")
    if kind == "order" and len(picks) != item_count:
        raise ValueError("请排完全部步骤")
    if kind in ("choice", "diagnose") and len(picks) != 1:
        raise ValueError("请选择一项")


def objective_outcome(exercise, picks: list[int], *, helped: bool):
    """Return no local outcome for exercises that have no stored answer key."""
    key = exercise.get("answer_key")
    if key is None:
        return None
    correct = set(picks) == set(key) if exercise["kind"] == "multiple" else picks == key
    if not correct:
        return "retry"
    return "assisted" if helped else "pass"
