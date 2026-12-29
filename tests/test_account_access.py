from test_api import core as core


def test_account_controls(core):
    c, _ = core
    login = dict(name="demo", password="a-safe-example")
    other = c.post("/api/auth/login", json=login).json()["token"]
    assert c.get("/api/account/access").json()["others"] == 1
    endpoint = "/api/account/access"
    assert c.post(endpoint, json=dict(action="password", password="wrong-old")).status_code == 403
    current = dict(password=login["password"])
    assert c.post(endpoint, json=dict(action="signout", **current)).is_success
    assert c.get(endpoint, headers={"Authorization":"Bearer "+other}).status_code == 401
    assert c.get(endpoint).json()["others"] == 0
    old = c.post(endpoint, json=dict(action="recovery", **current)).json()["code"]
    result = c.post(endpoint, json=dict(action="recovery", **current))
    assert result.headers["cache-control"] == "no-store"
    assert old != result.json()["code"]
    reset = dict(name="demo", replacement="one-time-next", code=old)
    assert c.post("/api/account/reset", json=reset).status_code == 403
    reset["code"] = result.json()["code"]
    assert c.post("/api/account/reset", json=reset).is_success
    assert c.post("/api/account/reset", json=reset).status_code == 403
    assert c.get(endpoint).status_code == 401
    assert c.post("/api/auth/login", json=login).status_code == 401
    login["password"] = reset["replacement"]
    token = c.post("/api/auth/login", json=login).json()["token"]
    c.headers["Authorization"] = "Bearer " + token
    assert not c.get(endpoint).json()["recovery"]
    assert c.post(endpoint, json=dict(action="password", password=login["password"],
                                      replacement="new-test-password")).is_success
    assert c.get(endpoint).status_code == 401
    assert c.post("/api/auth/login", json=login).status_code == 401
    assert c.post("/api/auth/login", json=dict(name="demo", password="new-test-password")).is_success


def test_throttle_is_separate_from_reset(core):
    c, _ = core
    for i in range(9):
        r = c.post("/api/auth/login", json=dict(name="demo", password="not-correct"))
        assert r.status_code == (401 if i < 8 else 429)
    assert c.post("/api/account/reset", json=dict(
        name="demo", code="bad", replacement="test-password"
    )).status_code == 403
