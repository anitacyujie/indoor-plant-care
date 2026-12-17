import time

from uuid import uuid4

import jwt
import pytest
from freezegun import freeze_time

from tools.local_access import HEADER, ORIGIN, LocalAccess


def assertion(provider, case):
    if case == "missing":
        return ""
    if case == "forged":
        return LocalAccess().assertion()
    return provider.assertion(**{
        "expired": {"exp": int(time.time()) - 1},
        "issuer": {"iss": "https://untrusted.example.test"},
        "audience": {"aud": ["unrelated"]},
        "other": {"email": "other@example.test", "sub": "other"},
        "global": {"type": "org"},
    }[case])


POT = "Secret fern"


def create_pot(client):
    response = client.post("/pots", json={"request_id": str(uuid4()), "names": [POT]})
    assert response.status_code == 201
    return response.json()


INVALID = ["missing", "forged", "expired", "issuer", "audience", "other", "global"]


def create_catalogue(client, product, medium):
    records = {}
    for path, data in [("/products", product), ("/growing-media", medium)]:
        response = client.post(path, json=data)
        assert response.status_code == 201
        records[path] = response.json()
    return records


def assert_catalogue_unchanged(client, records):
    for path, original in records.items():
        response = client.get(path)
        assert response.status_code == 200
        assert response.json() == [original]


def test_owner_catalogue_access(private_client, provider, product, medium):
    client = private_client
    client.headers[HEADER] = provider.assertion()
    response = client.post("/session")
    assert response.status_code == 204
    cookie = response.headers["set-cookie"].lower()
    assert {"secure", "httponly", "samesite=strict"} <= set(cookie.split("; "))
    for path, data in [("/products", product), ("/growing-media", medium)]:
        saved = client.post(path, json=data)
        assert saved.status_code == 201
        item = saved.json()
        detail = f"{path}/{item['id']}"
        assert client.get(path).json() == [item]
        assert client.get(detail).json()["name"] == data["name"]
        other = client.post(path, json=data | {"name": "Keep me"}).json()
        assert client.put(detail, json=data | {"name": "Changed"}).status_code == 200
        assert client.get(detail).json()["name"] == "Changed"
        assert client.delete(detail).status_code == 204
        assert client.get(path).json() == [other]
    assert client.post("/register").status_code == 404


@pytest.mark.parametrize("case", INVALID + [
    "OWNER_EMAIL", "ACCESS_ISSUER", "ACCESS_AUDIENCE", "APP_ORIGIN", "keys", "cross-site",
])
def test_private_sign_in_restrictions(private_client, provider, monkeypatch, case):
    client = private_client
    client.headers[HEADER] = assertion(provider, case) if case in INVALID else provider.assertion()
    client.headers["Cf-Access-Authenticated-User-Email"] = "owner@example.test"
    if case.isupper():
        monkeypatch.delenv(case)
    if case == "keys":
        # Simulate a cold cache for a newly configured issuer.
        issuer = "https://offline.cloudflareaccess.com"
        monkeypatch.setenv("ACCESS_ISSUER", issuer)
        client.headers[HEADER] = provider.assertion(iss=issuer)

        def unavailable(self):
            raise jwt.PyJWKClientConnectionError("offline")

        monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", unavailable)
    if case == "cross-site":
        client.headers["Origin"] = "https://other.example.test"
    response = client.post("/session")
    assert response.status_code in (401, 403, 503)
    assert "set-cookie" not in response.headers


@pytest.mark.parametrize("case", INVALID + ["anonymous", "no-cookie", "unknown-cookie", "unrelated", "cross-site"])
def test_denied_catalogue_access(private_client, provider, product, medium, case):
    client = private_client
    valid = provider.assertion()
    client.headers[HEADER] = valid
    assert client.post("/session").status_code == 204
    records = create_catalogue(client, product, medium)
    pots = create_pot(client)

    if case in INVALID:
        client.headers[HEADER] = assertion(provider, case)
    elif case == "unrelated":
        client.headers[HEADER] = provider.assertion(sub="different-account")
    elif case == "cross-site":
        client.headers["Origin"] = "https://unrelated.example.test"
    else:
        client.cookies.clear()
        if case == "anonymous":
            del client.headers[HEADER]
        if case == "unknown-cookie":
            client.cookies.set("__Host-workspace", "unissued")
    for path, data in [("/products", product), ("/growing-media", medium)]:
        detail = f"{path}/{records[path]['id']}"
        changed = data | {"name": "Forbidden"}
        requests = [("POST", path, changed), ("PUT", detail, changed), ("DELETE", detail, None)]
        if case != "cross-site":
            requests += [("GET", path, None), ("GET", detail, None)]
        for method, url, body in requests:
            denied = client.request(method, url, json=body)
            assert denied.status_code in (401, 403), (case, method, url)
            assert data["name"] not in denied.text
    pot_requests = [("POST", "/pots", {"request_id": str(uuid4()), "names": ["Forbidden"]})]
    if case != "cross-site":
        pot_requests.append(("GET", "/pots", None))
    for method, url, body in pot_requests:
        denied = client.request(method, url, json=body)
        assert denied.status_code in (401, 403), (case, method, url)
        assert POT not in denied.text
    client.headers.update({HEADER: valid, "Origin": ORIGIN})
    if case != "cross-site":
        assert client.post("/session").status_code == 204
    assert_catalogue_unchanged(client, records)
    assert client.get("/pots").json() == pots


@pytest.mark.parametrize("offset", [0, 1])
def test_session_expiry(private_client, provider, product, medium, offset):
    client = private_client
    with freeze_time("2030-01-01 00:00:00", real_asyncio=True) as clock:
        client.headers[HEADER] = provider.assertion()
        result = client.post("/session")
        old_cookie = result.cookies["__Host-workspace"]
        records = create_catalogue(client, product, medium)
        clock.move_to("2030-01-02 00:00:00")
        client.headers[HEADER] = provider.assertion()
        client.cookies.clear()
        second_cookie = client.post("/session").cookies["__Host-workspace"]
        clock.move_to("2030-01-30 23:59:59")
        client.headers[HEADER] = provider.assertion()
        client.cookies.clear()
        client.cookies.set("__Host-workspace", old_cookie)
        assert client.get("/products").json() == [records["/products"]]
        clock.tick(1 + offset)
        for path, data in [("/products", product), ("/growing-media", medium)]:
            detail = f"{path}/{records[path]['id']}"
            assert client.get(path).status_code == 401
            assert client.get(detail).status_code == 401
            assert client.post(path, json=data | {"name": "Too late"}).status_code == 401
            assert client.put(detail, json=data | {"name": "Too late"}).status_code == 401
            assert client.delete(detail).status_code == 401
        client.cookies.clear()
        client.headers[HEADER] = provider.assertion()
        assert client.post("/session").status_code == 204
        assert_catalogue_unchanged(client, records)
        client.cookies.clear()
        client.cookies.set("__Host-workspace", second_cookie)
        assert_catalogue_unchanged(client, records)


def test_sign_out_and_replay(client, provider, product):
    original = client.post("/products", json=product).json()
    pots = create_pot(client)
    cookie = client.cookies["__Host-workspace"]
    assert client.post("/logout", headers={"Origin": "https://other.example.test"}).status_code == 403
    assert client.get("/products").json() == [original]
    with freeze_time(real_asyncio=True) as clock:
        response = client.post("/logout")
        assert response.status_code == 204
        assert "__Host-workspace" not in client.cookies
        client.cookies.set("__Host-workspace", cookie)
        assert client.get("/products").status_code == 401
        assert client.get("/pots").status_code == 401
        assert client.post("/session").status_code == 401
        client.cookies.clear()
        assert client.post("/session").status_code == 401
        clock.tick(30)
        at_limit = provider.assertion()
        assert client.post("/session", headers={HEADER: at_limit}).status_code == 401
        clock.tick(1)
        assert client.post("/session", headers={HEADER: at_limit}).status_code == 401
        assert client.post("/session").status_code == 401
        client.headers[HEADER] = provider.assertion()
        assert client.post("/session").status_code == 204
        assert client.get("/products").json() == [original]
        assert client.get("/pots").json() == pots
        client.cookies.clear()
        client.cookies.set("__Host-workspace", cookie)
        assert client.get("/products").status_code == 401
