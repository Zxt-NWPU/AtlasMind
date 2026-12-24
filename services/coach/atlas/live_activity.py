"""Presentation-independent, read-only live activity for an opted-in short lesson.

The native client owns OS permissions, publication and local navigation.
No learner text or external IDs belong in system-surface data.
"""

import hashlib

from . import study_session

TTL = 15 * 60


def snapshot(state, now):
    base = {"version": 1, "revision": state["revision"], "server_ms": int(now * 1000)}
    lesson = study_session.current(state)
    inactive = base | {"state": "end"}
    if not lesson or lesson["status"] != "active" or state.get("_trash"):
        return inactive
    exercise = state.get("exercise")
    if not exercise or lesson["exercise"] != exercise["id"]:
        return inactive
    start = lesson.get("updated_at", lesson["started_at"])
    last = next(
        (
            r.get("at")
            for r in reversed(state["history"])
            if lesson.get("step") and r.get("id") == lesson["step"]
        ),
        None,
    )
    # Start a new local elapsed timer after resuming; never count paused days.
    until = max(start, last or start) + TTL
    if start > now or (last and last > now) or until <= now:
        return inactive
    identity = f"{lesson['task']}:{lesson['scope']}:{lesson['started_at']}"
    return base | {
        "state": "active",
        "activity": hashlib.sha256(identity.encode()).hexdigest()[:32],
        "since_ms": int(start * 1000),
        "expires_ms": int(until * 1000),
        "round": len(exercise.get("path", [])) + 1,
        "action": "resume",
    }
