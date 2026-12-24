"""Resume an explicit teaching focus while preserving the original exercise."""

from .domain import public_exercise
from .evidence import unavailable_sources

ACTIONS = {
    "今天先到这里": "pause",
    "继续昨天那一步": "resume",
}
REPLIES = {
    "start": "先按原题试一次，这次只观察一个标准。",
    "pause": "已暂停。下次从这道题的当前步骤继续。",
    "resume": "继续这一小步，之前的作答和提示都在。",
    "stop": "已结束小课。原练习仍可打开。",
}


def requested(turn, plain):
    if turn.lesson_action:
        return turn.lesson_action
    if plain:
        return ACTIONS.get(turn.text.strip().rstrip("。！!"))


def original(exercise):
    return exercise.get("_original_id") or exercise["id"]


def kind(exercise):
    if exercise.get("rehearsal"):
        return "rehearsal"
    if exercise.get("letter"):
        return "letter"
    return "review" if exercise.get("review") else "practice"


def bind(state, exercise, now, criterion=None):
    if not exercise or not exercise.get("criteria") or state.get("pending"):
        return None
    node = exercise["node"]
    if not (scope := state["scopes"].get(node)):
        return None
    chosen = criterion if criterion is not None else 0
    if not 0 <= chosen < len(exercise["criteria"]):
        raise ValueError("请选择原题的一项标准")
    source = exercise.get("based_on")
    return dict(
        node=node,
        scope=scope,
        task=original(exercise),
        exercise=exercise["id"],
        kind=kind(exercise),
        criterion=chosen,
        standard=exercise["criteria"][chosen],
        status="active",
        started_at=now,
        source=source,
    )


def current(state):
    lesson = state.get("_lesson_session")
    if not lesson:
        return None
    exercise = state.get("exercise")
    if lesson["status"] in ("complete", "stopped", "stale"):
        return lesson
    if (
        not exercise
        or state.get("pending")
        or state.get("_trash")
        or state["scopes"].get(lesson["node"]) != lesson["scope"]
        or exercise["id"] != lesson["exercise"]
        or (lesson.get("source") and lesson["source"] in unavailable_sources(state))
    ):
        return lesson | {"status": "stale"}
    return lesson


def control(state, action, now, criterion=None):
    lesson = current(state)
    if action == "start" or (action == "pause" and not lesson):
        lesson = bind(state, state.get("exercise"), now, criterion)
        if not lesson:
            return "当前没有可续的小课，请先打开一个练习。"
    if not lesson or lesson["status"] in ("complete", "stopped", "stale"):
        return "当前没有可续的小课，请先打开一个练习。"
    lesson = lesson | {
        "status": {"pause": "paused", "stop": "stopped"}.get(action, "active"),
        "updated_at": now,
    }
    state["_lesson_session"] = lesson
    return REPLIES[action]


def advance(state, before, command, row):
    lesson = state.get("_lesson_session")
    if not lesson or lesson["status"] not in ("active", "paused") or not before:
        return
    if before["id"] != lesson["exercise"]:
        return
    after = state.get("exercise")
    if command in ("submit", "hint"):
        if (
            after
            and after["node"] == lesson["node"]
            and (after["id"] == before["id"] or row.get("follow"))
        ):
            lesson.update(exercise=after["id"], status="active", step=row["id"])
        elif row.get("outcome"):
            lesson.update(status="complete", step=row["id"], outcome=row["outcome"])
    elif command == "end_dialogue":
        lesson["status"] = "stopped"
    else:
        lesson["status"] = current(state)["status"]


def view(state):
    lesson = current(state)
    if not lesson:
        return None
    visible = {k: v for k, v in lesson.items() if k != "source"}
    if lesson["status"] not in ("active", "paused"):
        return visible
    exercise = state["exercise"]
    return visible | {
        "prompt": exercise["prompt"],
        "helped": bool(exercise.get("assisted")),
        "hint_level": 2
        if exercise.get("hint_detail")
        else int(bool(exercise.get("hint"))),
        "turns": len(exercise.get("path", [])),
        "actions": ["resume" if lesson["status"] == "paused" else "pause", "stop"],
    }


def recovery(state, advice):
    return {
        "revision": state["revision"],
        "name": state["name"],
        "current": state["current"],
        "pending": bool(state.get("pending")),
        "exercise": public_exercise(state["exercise"]),
        "lesson_session": view(state),
        "history_count": len(state["history"]),
        "next_practice": advice,
    }
