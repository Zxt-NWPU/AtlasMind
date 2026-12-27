"""Concurrency, failure and TTL checks for fixed-topic remote lookups."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event, Lock

import pytest

from atlas import public_sources, remote_lessons


@pytest.fixture(autouse=True)
def clear_public_cache():
    with public_sources._lock:
        public_sources._docs.clear()
        public_sources._inflight.clear()
    yield
    with public_sources._lock:
        public_sources._docs.clear()
        public_sources._inflight.clear()


def concurrent_same_key(source, key, patcher):
    entered = Event()
    release = Event()
    count = 0
    count_lock = Lock()

    async def fetch(*_args):
        nonlocal count
        with count_lock:
            count += 1
        entered.set()
        await asyncio.to_thread(release.wait, 5)
        return [{"title": "合成结果", "summary": "固定主题", "url": "https://example.org/"}]

    patcher(fetch)
    gate = Barrier(9)

    def worker():
        gate.wait(timeout=5)
        return public_sources.lookup(source, key)

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(worker) for _ in range(8)]
        gate.wait(timeout=5)
        assert entered.wait(5), "冷缓存没有启动上游"
        release.set()
        results = [f.result(timeout=5) for f in futures]
    assert count == 1
    results[0][0]["title"] = "调用者副本已改"
    assert all(row[0]["title"] == "合成结果" for row in results[1:])
    return count, [len(rows) for rows in results]


def track_flight_waiters(monkeypatch, expected):
    all_waiting = Event()
    count = 0
    count_lock = Lock()

    class WaitEvent:
        def __init__(self):
            self.inner = Event()

        def wait(self, timeout=None):
            nonlocal count
            with count_lock:
                count += 1
                if count == expected:
                    all_waiting.set()
            return self.inner.wait(timeout)

        def set(self):
            self.inner.set()

    class Flight:
        def __init__(self):
            self.event = WaitEvent()
            self.rows = None

    monkeypatch.setattr(public_sources, "_Flight", Flight)
    return all_waiting


@pytest.mark.parametrize(
    ("source", "key"),
    [
        ("context7", "pandas_group"),
        ("deepwiki", "pandas_group"),
        ("cloudflare", "worker_fetch"),
        ("learn", "typescript"),
    ],
)
def test_eight_same_key_cold_requests_share_one_fetch(monkeypatch, source, key):
    if source == "learn":
        counts = concurrent_same_key(source, key, lambda fetch: monkeypatch.setattr(public_sources, "microsoft", fetch))
    else:
        counts = concurrent_same_key(source, key, lambda fetch: monkeypatch.setattr(remote_lessons, "fetch", fetch))
    assert counts == (1, [1] * 8)


def test_different_keys_and_services_fetch_in_parallel(monkeypatch):
    entered = set()
    entered_lock = Lock()
    all_entered = Event()
    release = Event()

    async def fetch(service, key):
        with entered_lock:
            entered.add((service, key))
            if len(entered) == 3:
                all_entered.set()
        await asyncio.to_thread(release.wait, 5)
        return [{"title": service + "/" + key}]

    monkeypatch.setattr(remote_lessons, "fetch", fetch)
    with ThreadPoolExecutor(max_workers=3) as pool:
        one = pool.submit(public_sources.lookup, "context7", "pandas_group")
        two = pool.submit(public_sources.lookup, "context7", "pandas_null")
        three = pool.submit(public_sources.lookup, "deepwiki", "pandas_group")
        assert all_entered.wait(5), entered
        release.set()
        assert one.result(timeout=5) and two.result(timeout=5) and three.result(timeout=5)
    assert entered == {("context7", "pandas_group"), ("context7", "pandas_null"), ("deepwiki", "pandas_group")}
    assert len(public_sources._inflight) == 0


@pytest.mark.parametrize("failure", ["exception", "empty", "timeout", "tool_missing"])
def test_failure_is_shared_then_user_can_retry(monkeypatch, failure):
    release = Event()
    entered = Event()
    calls = []

    async def bad_fetch(*_args):
        calls.append("failed upstream")
        entered.set()
        await asyncio.to_thread(release.wait, 5)
        if failure == "empty":
            return []
        if failure == "timeout":
            raise asyncio.TimeoutError("synthetic timeout")
        if failure == "tool_missing":
            raise RuntimeError("read only tool is unavailable")
        raise OSError("synthetic transport failure")

    monkeypatch.setattr(remote_lessons, "fetch", bad_fetch)
    all_waiting = track_flight_waiters(monkeypatch, 7)
    gate = Barrier(9)

    def worker():
        gate.wait(timeout=5)
        return public_sources.lookup("context7", "pandas_group")

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(worker) for _ in range(8)]
        gate.wait(timeout=5)
        assert entered.wait(5)
        assert all_waiting.wait(5), "并发调用尚未全部进入共享等待"
        release.set()
        assert [f.result(timeout=5) for f in futures] == [[]] * 8
    assert calls == ["failed upstream"]
    assert not public_sources._docs and not public_sources._inflight

    async def good_fetch(*_args):
        calls.append("explicit next call")
        return [{"title": "recovered"}]

    monkeypatch.setattr(remote_lessons, "fetch", good_fetch)
    assert public_sources.lookup("context7", "pandas_group") == [{"title": "recovered"}]
    assert calls == ["failed upstream", "explicit next call"]


def test_cache_ttl_expiry_and_concurrent_refresh(monkeypatch):
    now = [100.0]
    calls = []
    entered_refresh = Event()
    release_refresh = Event()
    monkeypatch.setattr(public_sources, "monotonic", lambda: now[0])

    async def fetch(*_args):
        calls.append(now[0])
        if now[0] >= 1900:
            entered_refresh.set()
            await asyncio.to_thread(release_refresh.wait, 5)
        return [{"title": f"version {len(calls)}"}]

    monkeypatch.setattr(remote_lessons, "fetch", fetch)
    assert public_sources.lookup("context7", "pandas_group")[0]["title"] == "version 1"
    now[0] = 1899.999
    assert public_sources.lookup("context7", "pandas_group")[0]["title"] == "version 1"
    assert calls == [100.0]

    now[0] = 1900.0
    gate = Barrier(9)

    def worker():
        gate.wait(timeout=5)
        return public_sources.lookup("context7", "pandas_group")

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(worker) for _ in range(8)]
        gate.wait(timeout=5)
        assert entered_refresh.wait(5), "到期后没有启动上游刷新"
        release_refresh.set()
        results = [future.result(timeout=5) for future in futures]
    assert calls == [100.0, 1900.0]
    assert [rows[0]["title"] for rows in results] == ["version 2"] * 8
    results[0][0]["title"] = "刷新调用者改动"
    assert all(rows[0]["title"] == "version 2" for rows in results[1:])
    assert public_sources.lookup("context7", "pandas_group")[0]["title"] == "version 2"
    assert calls == [100.0, 1900.0]


@pytest.mark.parametrize("source,key", [("context7", "10.1000/private"), ("deepwiki", "https://example.org"), ("cloudflare", "learner text"), ("learn", "learner text")])
def test_only_fixed_public_keys_enter_shared_state(monkeypatch, source, key):
    monkeypatch.setattr(remote_lessons, "fetch", lambda *_: pytest.fail("invalid key reached upstream"))
    monkeypatch.setattr(public_sources, "microsoft", lambda *_: pytest.fail("invalid key reached upstream"))
    assert public_sources.lookup(source, key) == []
    assert not public_sources._docs and not public_sources._inflight
