"""Durable guard for model work whose outcome can be unknown after a disconnect."""

import httpx

SCHEMA = """
CREATE TABLE IF NOT EXISTS requests(
    coach TEXT NOT NULL,
    request TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    status TEXT NOT NULL,
    created REAL NOT NULL,
    PRIMARY KEY(coach,request)
);
"""
RUNNING_SECONDS = 16 * 60


def get(con, coach, request, now):
    row = con.execute(
        "SELECT fingerprint,status,created FROM requests WHERE coach=? AND request=?",
        (coach, request),
    ).fetchone()
    if row is None:
        return None
    status = (
        "unknown" if row[1] == "running" and now - row[2] > RUNNING_SECONDS else row[1]
    )
    return {"fingerprint": row[0], "status": status}


def claim(con, coach, request, fingerprint, now):
    if con.execute(
        "SELECT 1 FROM requests WHERE coach=? AND status='running' AND created>=? LIMIT 1",
        (coach, now - RUNNING_SECONDS),
    ).fetchone():
        return False
    return (
        con.execute(
            "INSERT OR IGNORE INTO requests VALUES(?,?,?,'running',?)",
            (coach, request, fingerprint, now),
        ).rowcount
        == 1
    )


def finish(con, coach, request):
    con.execute("DELETE FROM requests WHERE coach=? AND request=?", (coach, request))


def failed(con, coach, request, error):
    cause = error.__cause__ or error.__context__ or error
    if (
        isinstance(cause, (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout))
        or isinstance(cause, (ValueError, KeyError, TypeError, IndexError))
        or (
            isinstance(cause, httpx.HTTPStatusError)
            and cause.response.status_code < 500
        )
        or getattr(error, "status_code", None) in (400, 404, 422)
    ):
        finish(con, coach, request)
    else:
        con.execute(
            "UPDATE requests SET status='unknown' WHERE coach=? AND request=?",
            (coach, request),
        )
