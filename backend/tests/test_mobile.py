"""A mobile browser talking to the private app behind a simulated Access gateway."""

import json
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi.testclient import TestClient
from freezegun import freeze_time
from playwright.sync_api import expect, sync_playwright
from sqlalchemy.orm import Session

from app.main import app
from app.products.models import Product, ProductFormulation
from tools.local_access import HEADER, ORIGIN


def test_mobile_collection_states(client, provider, product, medium, isolated_engine):
    authenticated = False
    unavailable = False
    token = provider.assertion()
    origin = TestClient(app, base_url=ORIGIN)

    def gateway(route):
        nonlocal authenticated
        request = route.request
        assert request.url.startswith(ORIGIN + "/")
        path = urlsplit(request.url).path
        if path == "/cdn-cgi/access/logout":
            authenticated = False
            return route.fulfill(content_type="text/html", body="<p>Signed out of Access</p>")
        if path == "/cdn-cgi/access/login":
            authenticated = True
            return route.fulfill(status=302, headers={"location": "/"})
        if not authenticated:
            return route.fulfill(content_type="text/html", body='<a href="/cdn-cgi/access/login">Google</a>')
        if path == "/growing-media" and unavailable:
            return route.fulfill(status=503)
        # Only the browser may carry cookies between requests.
        origin.cookies.clear()
        headers = request.all_headers()
        headers[HEADER] = token
        response = origin.request(request.method, path, headers=headers)
        route.fulfill(status=response.status_code, headers=dict(response.headers), body=response.content)

    with sync_playwright() as pw:
        channel = None if Path(pw.chromium.executable_path).exists() else "chrome"
        browser = pw.chromium.launch(channel=channel)
        page = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        page.route("**/*", gateway)
        page.goto(ORIGIN)
        page.get_by_text("Google").click()
        enter = page.get_by_role("button", name="Open catalogue")
        expect(enter).to_be_visible()
        enter.click()
        expect(page.get_by_text("Your catalogue is empty")).to_be_visible()
        expect(page.locator("body")).not_to_contain_text("Demo")
        for path, data in [("/products", product), ("/growing-media", medium)]:
            assert client.post(path, json=data).status_code == 201
        # A migrated supplement without form; the API can no longer write one.
        with Session(isolated_engine) as session:
            silica = Product(brand=product["brand"], name="Silica", role="supplement", physical_form=None)
            silica.formulations = [ProductFormulation()]
            session.add(silica)
            session.commit()
        unavailable = True
        page.reload()
        retry = page.get_by_role("button", name="Retry")
        expect(retry).to_be_visible()
        expect(page.locator("body")).not_to_contain_text("Your catalogue is empty")
        unavailable = False
        retry.click()
        expect(page.get_by_text(product["name"])).to_be_visible()
        expect(page.get_by_text(medium["name"])).to_be_visible()
        expect(page.locator("body")).to_contain_text("Supplement", timeout=1200)
        assert any(p["role"] == "supplement" for p in client.get("/products").json())
        # Role and form from the read shape; an unknown form shows nothing.
        detail = lambda name: page.locator(".row", has_text=name).locator("p")
        expect(detail(product["name"])).to_have_text("Dyna-Gro · Fertilizer · liquid")
        expect(detail("Silica")).to_have_text("Dyna-Gro · Supplement")
        for missing in ("undefined", "null"):
            expect(page.locator("body")).not_to_contain_text(missing)
        expect(page.locator("body")).not_to_contain_text("Demo")
        page.reload()
        expect(page.get_by_text(product["name"])).to_be_visible()
        token = provider.assertion(exp=1)
        page.reload()
        expect(enter).to_be_visible()
        expect(page.locator("body")).not_to_contain_text(product["name"])
        token = provider.assertion()
        enter.click()
        with freeze_time(real_asyncio=True) as clock:
            page.get_by_role("button", name="Sign out").click()
            expect(page.get_by_text("Signed out of Access")).to_be_visible()
            page.go_back()
            expect(page.get_by_text("Google")).to_be_visible()
            expect(page.locator("body")).not_to_contain_text(product["name"])
            clock.tick(5)
            token = provider.assertion()
            page.get_by_text("Google").click()
            enter.click(timeout=4000)
            restart = page.get_by_role("button", name="Restart Access")
            expect(restart).to_be_visible(timeout=2000)
            expect(page.locator("body")).to_contain_text("30 seconds")
            restart.click()
            expect(page.get_by_text("Signed out of Access")).to_be_visible()
            clock.tick(26)
            token = provider.assertion()
            page.goto(ORIGIN)
            page.get_by_text("Google").click()
            enter.click(timeout=4000)
            expect(page.get_by_text(product["name"])).to_be_visible()
        browser.close()


def test_sign_out_during_load(provider, client, product):
    assert client.post("/products", json=product).status_code == 201
    origin = TestClient(app, base_url=ORIGIN)
    token = provider.assertion()
    pending = {}
    fail_first = True

    def gateway(route):
        nonlocal fail_first
        request = route.request
        path = urlsplit(request.url).path
        headers = request.all_headers()
        if path == "/products" and "cookie" in headers and fail_first:
            fail_first = False
            return route.fulfill(status=503)
        origin.cookies.clear()
        response = origin.request(request.method, path, headers=headers | {HEADER: token})
        reply = dict(status=response.status_code, headers=dict(response.headers), body=response.content)
        if path in ("/growing-media", "/logout"):
            pending[path] = (route, reply)
        else:
            route.fulfill(**reply)

    with sync_playwright() as pw:
        channel = None if Path(pw.chromium.executable_path).exists() else "chrome"
        browser = pw.chromium.launch(channel=channel)
        page = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        page.route("**/*", gateway)
        page.goto(ORIGIN)
        page.get_by_role("button", name="Open catalogue").click(timeout=4000)
        retry = page.get_by_role("button", name="Retry")
        expect(retry).to_be_visible()
        logout = page.get_by_role("button", name="Sign out")
        expect(logout).to_be_visible(timeout=1500)
        with page.expect_request("**/growing-media", timeout=4000):
            retry.click()
        with page.expect_request("**/logout", timeout=4000):
            logout.click()
        expect(page.get_by_text("Signing out…")).to_be_visible()
        route, reply = pending["/growing-media"]
        assert reply["status"] == 200
        with page.expect_event("requestfinished", predicate=lambda r: r.url.endswith("/growing-media")):
            route.fulfill(**reply)
        page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
        expect(page.locator("body")).not_to_contain_text(product["name"], timeout=1000)
        expect(page.get_by_text("Signing out…")).to_be_visible()
        browser.close()


def open_mobile(pw, gateway, zone="UTC"):
    channel = None if Path(pw.chromium.executable_path).exists() else "chrome"
    browser = pw.chromium.launch(channel=channel)
    page = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, timezone_id=zone)
    page.route("**/*", gateway)
    page.goto(ORIGIN)
    page.get_by_role("button", name="Open catalogue").click(timeout=4000)
    return browser, page


def signed_in_gateway(provider, handle=None):
    """Forward the browser's requests to the app as the signed-in owner.

    handle(route, path, forward) may answer a request itself instead.
    """
    origin = TestClient(app, base_url=ORIGIN)
    token = provider.assertion()

    def forward(route):
        request = route.request
        origin.cookies.clear()
        response = origin.request(request.method, urlsplit(request.url).path,
                                  headers=request.all_headers() | {HEADER: token},
                                  content=request.post_data_buffer)
        return dict(status=response.status_code, headers=dict(response.headers), body=response.content)

    def gateway(route):
        path = urlsplit(route.request.url).path
        if handle is None or not handle(route, path, forward):
            route.fulfill(**forward(route))

    return gateway


def pot_names(page):
    return page.locator("#pots .pot strong").all_inner_texts()


def test_mobile_pots(provider, client):
    failing = True

    def handle(route, path, forward):
        nonlocal failing
        if path == "/pots" and route.request.method == "GET" and "cookie" in route.request.all_headers() and failing:
            failing = False
            route.fulfill(status=503)
            return True
        return False

    with sync_playwright() as pw:
        browser, page = open_mobile(pw, signed_in_gateway(provider, handle))
        retry = page.get_by_role("button", name="Retry")
        expect(retry).to_be_visible()
        expect(page.locator("body")).not_to_contain_text("No pots yet")
        retry.click()
        expect(page.get_by_text("No pots yet")).to_be_visible()

        page.get_by_role("button", name="New pot").click()
        name = page.get_by_label("Pot name")
        name.fill("  Monstera  ")
        name.press("Enter")
        expect(page.locator("#pots .pot")).to_have_count(1)
        expect(name).to_have_value("")
        expect(name).to_be_focused()
        expect(page.locator("#pots .pot").first).to_contain_text("Unknown")
        name.fill("Hoya")
        page.get_by_role("button", name="Save and add another").click()
        expect(page.locator("#pots .pot")).to_have_count(2)
        expect(name).to_have_value("")
        expect(name).to_be_focused()

        page.get_by_role("tab", name="Paste list").click()
        page.get_by_label("One name per line").fill("Fern\n\n  Pothos  \nFern\n")
        page.get_by_role("button", name="Check").click()
        expect(page.get_by_role("dialog")).to_contain_text("3 pots")
        expect(page.get_by_role("dialog")).to_contain_text("Fern ×2")
        page.get_by_role("button", name="Create 3 pots").click()
        expect(page.get_by_role("dialog")).to_be_hidden()
        expect(page.get_by_text("Saved 3 pots.")).to_be_visible()
        expect(page.locator("#pots .pot")).to_have_count(5)
        assert pot_names(page) == ["Monstera", "Hoya", "Fern", "Pothos", "Fern"]

        page.get_by_role("button", name="New pot").click()
        page.get_by_role("tab", name="Paste list").click()
        page.get_by_label("One name per line").fill("Hoya\n\n" + "F" * 31 + "\nPeperomia")
        page.get_by_role("button", name="Check").click()
        expect(page.get_by_role("dialog")).to_contain_text("Line 3")
        expect(page.get_by_role("button", name="Create", exact=False)).to_have_count(0)
        page.get_by_label("One name per line").fill("Ivy\u2028Jade")
        page.get_by_role("button", name="Check").click()
        page.get_by_role("button", name="Create 2 pots").click()
        expect(page.locator("#pots .pot")).to_have_count(7)
        assert [pot["name"] for pot in client.get("/pots").json()] == ["Monstera", "Hoya", "Fern", "Pothos", "Fern", "Ivy", "Jade"]

        more = client.post("/pots", json={"request_id": str(uuid4()), "names": [f"Pot {n}" for n in range(30)]})
        assert more.status_code == 201
        page.reload()
        expected = [pot["name"] for pot in client.get("/pots").json()]
        expect(page.locator("#pots .pot")).to_have_count(37)
        assert pot_names(page) == expected
        tile = page.locator("#pots .pot", has_text="Pot 25")
        tile.scroll_into_view_if_needed()
        before = page.evaluate("scrollY")
        assert before > 0
        tile.click()
        detail = page.get_by_role("dialog")
        expect(detail).to_contain_text("Pot 25")
        expect(detail.get_by_text("Unknown")).to_have_count(3)
        detail.get_by_role("button", name="Close").click()
        expect(detail).to_be_hidden()
        assert page.evaluate("scrollY") == before
        expect(tile).to_be_focused()
        browser.close()


def test_lost_create_response(provider, client):
    sent = []

    def handle(route, path, forward):
        if path == "/pots" and route.request.method == "POST":
            sent.append(json.loads(route.request.post_data)["request_id"])
            reply = forward(route)  # the server commits either way
            if len(sent) == 1:
                route.abort("connectionreset")
            else:
                route.fulfill(**reply)
            return True
        return False

    with sync_playwright() as pw:
        browser, page = open_mobile(pw, signed_in_gateway(provider, handle))
        page.get_by_role("button", name="New pot").click()
        page.get_by_role("tab", name="Paste list").click()
        text = page.get_by_label("One name per line")
        text.fill("Aloe\nCactus")
        page.get_by_role("button", name="Check").click()
        page.get_by_role("button", name="Create 2 pots").click()
        dialog = page.get_by_role("dialog")
        expect(dialog).to_contain_text("Pending confirmation")
        expect(text).to_have_value("Aloe\nCactus")
        expect(text).not_to_be_editable()
        page.get_by_role("button", name="Try again").click()
        expect(dialog).to_be_hidden()
        expect(page.locator("#pots .pot")).to_have_count(2)
        browser.close()
    assert len(sent) == 2 and sent[0] == sent[1]
    assert [pot["name"] for pot in client.get("/pots").json()] == ["Aloe", "Cactus"]


def test_lost_single_save_blocks_paste(provider, client):
    posts = []

    def handle(route, path, forward):
        if path == "/pots" and route.request.method == "POST":
            posts.append(json.loads(route.request.post_data))
            reply = forward(route)
            if len(posts) == 1:
                route.abort("connectionreset")
            else:
                route.fulfill(**reply)
            return True
        return False

    with sync_playwright() as pw:
        browser, page = open_mobile(pw, signed_in_gateway(provider, handle))
        page.get_by_role("button", name="New pot").click()
        name = page.get_by_label("Pot name")
        name.fill("Monstera")
        name.press("Enter")
        dialog = page.get_by_role("dialog")
        expect(dialog).to_contain_text("Pending confirmation")

        page.get_by_role("tab", name="Paste list").click()
        page.get_by_label("One name per line").fill("Aloe\nCactus")
        page.get_by_role("button", name="Check").click()
        expect(dialog).to_contain_text("Finish saving Monstera first")
        expect(page.get_by_role("button", name="Create 2 pots")).to_have_count(0)
        assert len(posts) == 1

        page.get_by_role("tab", name="One pot").click()
        page.get_by_role("button", name="Save and add another").click()
        expect(page.locator("#pots .pot")).to_have_count(1)
        page.get_by_role("tab", name="Paste list").click()
        page.get_by_role("button", name="Check").click()
        page.get_by_role("button", name="Create 2 pots").click()
        expect(page.locator("#pots .pot")).to_have_count(3)
        browser.close()
    assert posts[0] == posts[1]
    assert [pot["name"] for pot in client.get("/pots").json()] == ["Monstera", "Aloe", "Cactus"]


def holding_gateway(provider, paths):
    """Forward requests, but hold the replies to paths until the test releases them."""
    held = []

    def handle(route, path, forward):
        if path in paths and route.request.method == "POST":
            held.append((route, forward(route)))
            return True
        return False

    return signed_in_gateway(provider, handle), held


def test_double_submit_creates_once(provider, client):
    gateway, held = holding_gateway(provider, {"/pots"})
    with sync_playwright() as pw:
        browser, page = open_mobile(pw, gateway)
        page.get_by_role("button", name="New pot").click()
        name = page.get_by_label("Pot name")
        name.fill("Fern")
        name.press("Enter")
        name.press("Enter")
        expect(page.get_by_role("button", name="Save and add another")).to_be_disabled()
        page.wait_for_timeout(300)
        assert len(held) == 1
        route, reply = held.pop()
        route.fulfill(**reply)
        expect(page.locator("#pots .pot")).to_have_count(1)

        page.get_by_role("tab", name="Paste list").click()
        page.get_by_label("One name per line").fill("Aloe\nCactus")
        check = page.get_by_role("button", name="Check")
        check.click()
        page.get_by_role("button", name="Create 2 pots").click()
        expect(check).to_be_disabled()
        expect(page.get_by_role("button", name="Create 2 pots")).to_be_disabled()
        page.wait_for_timeout(300)
        assert len(held) == 1
        route, reply = held.pop()
        route.fulfill(**reply)
        expect(page.locator("#pots .pot")).to_have_count(3)
        browser.close()
    assert [pot["name"] for pot in client.get("/pots").json()] == ["Fern", "Aloe", "Cactus"]


def test_server_rejection_names_line(provider, client):
    def handle(route, path, forward):
        if path == "/pots" and route.request.method == "POST":
            detail = {"detail": [{"loc": ["body", "names", 1], "msg": "rejected", "type": "value_error"}]}
            route.fulfill(status=422, content_type="application/json", body=json.dumps(detail))
            return True
        return False

    with sync_playwright() as pw:
        browser, page = open_mobile(pw, signed_in_gateway(provider, handle))
        page.get_by_role("button", name="New pot").click()
        page.get_by_role("tab", name="Paste list").click()
        text = page.get_by_label("One name per line")
        text.fill("Hoya\nFern\n\x85")
        page.get_by_role("button", name="Check").click()
        dialog = page.get_by_role("dialog")
        expect(dialog).to_contain_text("Creates 2 pots")

        text.fill("Hoya\n\nFern")
        page.get_by_role("button", name="Check").click()
        page.get_by_role("button", name="Create 2 pots").click()
        expect(dialog).to_contain_text("Line 3: not accepted by the server.")
        expect(page.get_by_role("button", name="Create", exact=False)).to_have_count(0)
        expect(page.locator("#pots .pot")).to_have_count(0)
        browser.close()
    assert client.get("/pots").json() == []


def test_late_create_after_sign_out(provider, client):
    gateway, held = holding_gateway(provider, {"/pots", "/logout"})
    with sync_playwright() as pw:
        browser, page = open_mobile(pw, gateway)
        page.get_by_role("button", name="New pot").click()
        name = page.get_by_label("Pot name")
        name.fill("Secret fern")
        name.press("Enter")
        page.get_by_role("button", name="Close").click()
        with page.expect_request("**/logout"):
            page.get_by_role("button", name="Sign out").click()
        expect(page.get_by_text("Signing out…")).to_be_visible()
        pots_route, pots_reply = held[0]
        assert pots_reply["status"] == 201
        with page.expect_event("requestfinished", predicate=lambda r: r.url.endswith("/pots")):
            pots_route.fulfill(**pots_reply)
        page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
        expect(page.locator("body")).not_to_contain_text("Secret fern", timeout=1000)
        expect(page.get_by_text("Signing out…")).to_be_visible()
        browser.close()


def make_pots(client, count=1):
    return client.post("/pots", json={"request_id": str(uuid4()), "names": [f"Fern {i}" for i in range(count)]}).json()


def seed_water(client, pot, version, at):
    result = client.post(f"/pots/{pot}/water", json={
        "request_id": str(uuid4()), "version": version, "occurred_at": at,
    })
    assert result.status_code == 201
    return result.json()


def test_water_calendar(private_client, provider, monkeypatch):
    client = private_client
    with freeze_time("2026-03-09 07:01:00", real_asyncio=True):
        client.headers[HEADER] = provider.assertion()
        assert client.post("/session").status_code == 204
        make_pots(client)
        entry = seed_water(client, 1, 0, "2026-03-08T23:59:00-07:00")
        assert entry["occurred_at"] == "2026-03-09T06:59:00Z"
        assert entry["entered_at"] == "2026-03-09T07:01:00Z"
        for version, at in enumerate(["2026-03-08T09:59:00Z", "2026-03-08T10:01:00Z",
                                      "2025-11-02T08:59:00Z", "2025-11-02T09:01:00Z"], 1):
            seed_water(client, 1, version, at)
        with sync_playwright() as pw:
            browser, page = open_mobile(pw, signed_in_gateway(provider), zone="Asia/Tokyo")
            page.clock.set_fixed_time("2026-03-09T07:01:00Z")
            page.reload()
            tile = page.locator(".pot")
            expect(tile).to_contain_text("Yesterday")
            tile.click()
            dialog = page.get_by_role("dialog")
            for label in ["2026-03-08", "23:59", "01:59", "03:01"]:
                expect(dialog).to_contain_text(label)
            dialog.get_by_text("Show earlier history", exact=False).click()
            expect(dialog).to_contain_text("01:59 PDT")
            expect(dialog).to_contain_text("01:01 PST")
            monkeypatch.setenv("WORKSPACE_TIMEZONE", "Asia/Tokyo")
            page.reload()
            expect(tile).to_contain_text("Today")
            tile.click()
            expect(dialog).to_contain_text("15:59")
            page.keyboard.press("Escape")
            page.clock.install(time="2026-03-09T14:58:00Z")
            page.clock.pause_at("2026-03-09T14:59:00Z")
            page.reload()
            expect(tile).to_contain_text("Today")
            page.clock.fast_forward(120000)
            expect(tile).to_contain_text("Yesterday", timeout=800)
            browser.close()


def test_water_history_pages(client, provider):
    make_pots(client, 3)
    for i, day in enumerate(["06-30", "06-01", "05-31", "05-02", "03-22", "03-21", "03-21"]):
        seed_water(client, 1, i, f"2026-{day}T1{i}:00:00Z")
    seed_water(client, 2, 0, "2024-01-01T15:00:00Z")
    with sync_playwright() as pw:
        browser, page = open_mobile(pw, signed_in_gateway(provider))
        page.clock.set_fixed_time("2026-06-30T18:00:00Z")
        tiles = page.locator(".pot")
        tiles.first.click()
        history = page.locator("#history")
        earlier = history.get_by_text("Show earlier history", exact=False)
        entries = history.get_by_text("Plain water", exact=False)
        for count, left in [(2, 5), (4, 3)]:
            expect(entries).to_have_count(count)
            expect(earlier).to_contain_text(f"({left})")
            earlier.click()
        expect(entries).to_have_count(7)
        expect(earlier).to_have_count(0)
        assert history.locator("h3").all_inner_texts() == [
            "2026-06-30", "2026-06-01", "2026-05-31", "2026-05-02", "2026-03-22", "2026-03-21"]
        assert [s[:5] for s in entries.all_inner_texts()] == ["03:00", "04:00", "05:00", "06:00", "07:00", "09:00", "08:00"]
        history.get_by_text("Collapse").click()
        expect(entries).to_have_count(2)
        page.keyboard.press("Escape")
        tiles.nth(1).click()
        expect(earlier).to_contain_text("(1)")
        expect(entries).to_have_count(0)
        earlier.click()
        expect(entries).to_have_count(1)
        page.keyboard.press("Escape")
        tiles.last.click()
        expect(history).to_contain_text("No care yet")
        expect(earlier).to_have_count(0)
        browser.close()


def test_mobile_water(client, provider):
    make_pots(client, 30)
    held = []
    posts = []
    old_history = []

    def handle(route, path, forward):
        if path == "/pots/21/history" and not old_history:
            old_history.append((route, forward(route)))
            return True
        if path == "/pots" and route.request.method == "GET" and "cookie" in route.request.all_headers():
            rows = client.get("/pots").json()
            rows[20].update(last_fed_at="2026-06-29T12:00:00Z", last_supplemented_at="2026-06-27T12:00:00Z")
            route.fulfill(json=rows)
            return True
        if path.endswith("/water"):
            posts.append(path)
            if path == "/pots/21/water":
                held.append((route, forward(route)))
                return True
        return False

    with sync_playwright() as pw:
        browser, page = open_mobile(pw, signed_in_gateway(provider, handle))
        page.clock.set_fixed_time("2026-06-30T18:00:00Z")
        page.reload()
        tiles = page.locator(".pot")
        a = tiles.nth(20)
        expect(a).to_contain_text("Feed: Yesterday")
        expect(a).to_contain_text("Supplement: 3 days ago")
        expect(a).to_contain_text("Water: Unknown")
        a.evaluate("tile => tile.scrollIntoView({block:'center'})")
        before = page.evaluate("scrollY")
        a.click()
        expect(page.locator("#detail")).to_contain_text("Yesterday")
        page.keyboard.press("Escape")
        drops = page.get_by_role("button", name="Water", exact=True)
        drops.nth(20).dblclick()
        expect(drops.nth(20)).to_be_disabled()
        drops.nth(21).tap()
        expect(page.get_by_text("Saved", exact=True)).to_have_count(1)
        route, reply = held.pop()
        route.fulfill(**reply)
        expect(page.get_by_text("Saved", exact=True)).to_have_count(2)
        expect(a).to_contain_text("Water: Today")
        assert posts == ["/pots/21/water", "/pots/22/water"]
        assert page.evaluate("scrollY") == before > 0
        a.click()
        history = page.locator("#history")
        expect(history).to_contain_text("Plain water")
        old, empty = old_history[0]
        with page.expect_event("requestfinished", predicate=lambda r: r == old.request):
            old.fulfill(**empty)
        page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
        expect(history).to_contain_text("Plain water", timeout=500)
        assert pot_names(page) == [f"Fern {i}" for i in range(30)]
        page.reload()
        for label in ["Water: Today", "Feed: Yesterday", "Supplement: 3 days ago"]:
            expect(a).to_contain_text(label)
        browser.close()


def test_water_timeout(client, provider):
    make_pots(client, 3)
    sent = []

    def handle(route, path, forward):
        if path.endswith("/water"):
            sent.append((path, route.request.post_data))
            if len(sent) == 2:
                route.fulfill(status=401, json={"detail": "Sign in required"})
                return True
            if len(sent) in (1, 4, 6):
                if len(sent) != 4:
                    forward(route)
                route.abort()
                return True
        return False

    with sync_playwright() as pw:
        browser, page = open_mobile(pw, signed_in_gateway(provider, handle))
        for i in range(3):
            row = page.locator(".pot-row").nth(i)
            drop = row.get_by_role("button", name="Water", exact=True)
            drop.tap()
            expect(row).to_contain_text("Pending confirmation")
            assert len(sent) == [1, 4, 6][i]
            if i == 0:
                with page.expect_response("**/1/water"):
                    drop.tap()
                expect(drop).to_be_enabled()
                expect(row).to_contain_text("Pending confirmation")
                assert sent[0] == sent[1]
            if i < 2:
                drop.tap()
                expect(row).to_contain_text("Saved")
                assert sent[-1] == sent[-2]
            else:
                assert page.evaluate("localStorage.length + sessionStorage.length") == 0
                page.reload()
                expect(row).to_contain_text("Today")
                expect(row).not_to_contain_text("Pending")
                assert len(sent) == 6
            assert len(client.get(f"/pots/{i+1}/history").json()) == 1
        browser.close()


def test_stale_water(client, provider):
    make_pots(client)
    sent = []

    def handle(route, path, forward):
        if path.endswith("/water"):
            sent.append(route.request.post_data_json)
        return False

    with sync_playwright() as pw:
        browser, page = open_mobile(pw, signed_in_gateway(provider, handle))
        row = page.locator(".pot-row")
        expect(row).to_contain_text("Water: Unknown")
        now = page.evaluate("new Date().toISOString()")
        seed_water(client, 1, 0, now)
        drop = row.get_by_role("button", name="Water", exact=True)
        drop.tap()
        expect(row).to_contain_text("Not saved")
        expect(row).to_contain_text("Today")
        assert len(client.get("/pots/1/history").json()) == 1
        drop.tap()
        expect(row).to_contain_text("Saved")
        assert sent[0]["request_id"] != sent[1]["request_id"]
        assert [s["version"] for s in sent] == [0, 1]
        assert len(client.get("/pots/1/history").json()) == 2
        browser.close()


def test_water_shortcut(client, provider):
    make_pots(client, 2)
    gateway, held = holding_gateway(provider, {"/pots/1/water"})
    with sync_playwright() as pw:
        browser, page = open_mobile(pw, gateway)
        page.clock.install(time="2026-06-30T18:00:00Z")
        page.clock.pause_at("2026-06-30T18:01:00Z")
        a, b = page.locator(".pot-row").first, page.locator(".pot-row").last
        with page.expect_request("**/1/water"):
            a.get_by_label("Water").click()
        page.clock.fast_forward(3000)
        b.get_by_label("Water").click()
        expect(b).to_contain_text("Saved")
        page.clock.fast_forward(500)
        route, reply = held.pop()
        route.fulfill(**reply)
        expect(a).to_contain_text("Saved")
        page.clock.fast_forward(4499)
        expect(b).to_contain_text("Undo")
        page.clock.fast_forward(1)
        expect(b.get_by_label("Water")).to_be_visible()
        b.get_by_label("Water").click()
        expect(b).to_contain_text("Saved")
        page.clock.fast_forward(499)
        a.get_by_text("Undo").click(timeout=2000)
        expect(a).to_contain_text("Water: Unknown")
        assert client.get("/pots/1/history").json() == []
        assert len(client.get("/pots/2/history").json()) == 2
        page.reload()
        expect(b.get_by_label("Water")).to_be_visible()
        browser.close()


def test_water_history_undo(client, provider):
    make_pots(client)
    seed_water(client, 1, 0, "2024-01-01T16:00:00Z")
    # Keep the second save within its shortcut window.
    with sync_playwright() as pw:
        browser, page = open_mobile(pw, signed_in_gateway(provider))
        page.clock.set_fixed_time("2026-06-30T18:00:00Z")
        page.get_by_label("Water").click()
        expect(page.locator(".pot-row")).to_contain_text("Saved")
        latest = client.get("/pots/1/history").json()[0]
        page.locator(".pot").click()
        history = page.locator("#history")
        earlier = history.get_by_text("Show earlier history", exact=False)
        earlier.click()
        menus = history.locator("summary")
        expect(menus).to_have_count(2)
        menus.last.click()
        confirm = [False, True, True]

        def decide(dialog):
            if confirm.pop(0):
                dialog.accept()
            else:
                dialog.dismiss()

        page.on("dialog", decide)
        undo = history.get_by_text("Undo", exact=True)
        undo.last.click()
        assert confirm == [True, True]
        assert len(client.get("/pots/1/history").json()) == 2
        undo.last.click()
        expect(menus).to_have_count(1)
        expect(earlier).to_have_count(0)
        assert client.get("/pots/1/history").json() == [latest]
        expect(page.locator(".pot-row")).to_contain_text("Saved", timeout=500)
        menus.first.click()
        undo.first.click()
        expect(history).to_contain_text("No care yet")
        assert not confirm
        page.reload()
        expect(page.locator(".pot")).to_contain_text("Water: Unknown")
        browser.close()


def test_undo_failure(client, provider):
    make_pots(client, 3)
    calls = []

    def handle(route, path, forward):
        if "/undo/" not in path:
            return False
        calls.append(path)
        if len(calls) == 1:
            route.fulfill(status=409, json={"detail": "Rejected"})
        elif len(calls) <= 3:
            if len(calls) == 2:
                forward(route)
            route.abort()
        else:
            return False
        return True

    with sync_playwright() as pw:
        browser, page = open_mobile(pw, signed_in_gateway(provider, handle))
        rows = page.locator(".pot-row")
        for i in range(3):
            row = rows.nth(i)
            row.get_by_label("Water").click()
            row.get_by_text("Undo").click(timeout=2500)
            expect(row).to_contain_text("Undo failed" if i == 0 else "Refresh and check history")
            expect(row.get_by_label("Water")).to_be_visible()
        page.reload()
        page.on("dialog", lambda dialog: dialog.accept())
        for i in [1, 0, 2]:
            rows.nth(i).locator(".pot").click()
            history = page.locator("#history")
            if i != 1:
                history.locator("summary").click(timeout=2500)
                history.get_by_text("Undo").click()
            expect(history).to_contain_text("No care yet")
            page.keyboard.press("Escape")
        assert len(calls) == 5
        browser.close()


# --- T05: register and edit products on the phone (W01, W02)


def product_rows(page):
    return page.locator("#products .row")


def test_mobile_register_product(provider, client):
    with sync_playwright() as pw:
        browser, page = open_mobile(pw, signed_in_gateway(provider))
        page.get_by_role("button", name="Add product").click()
        sheet = page.get_by_role("dialog")
        # Quick registration: no label details and no prompt for them.
        expect(sheet.locator("input, textarea, select")).to_have_count(8)
        for absent in ("NPK", "nitrogen", "direction", "dose"):
            expect(sheet).not_to_contain_text(absent, ignore_case=True)
        sheet.get_by_label("Brand").fill("Acme")
        sheet.get_by_label("Name").fill("Silica")
        sheet.get_by_role("radio", name="Supplement").check()
        sheet.get_by_role("radio", name="Liquid").check()
        sheet.get_by_role("button", name="Save product").click()
        expect(sheet).to_be_hidden()
        expect(product_rows(page)).to_have_count(1)
        expect(product_rows(page).first).to_contain_text("Silica")
        expect(product_rows(page).first).to_contain_text("Acme · Supplement · liquid")
        browser.close()
    [saved] = client.get("/products").json()
    assert (saved["brand"], saved["name"], saved["role"], saved["physical_form"]) == (
        "Acme", "Silica", "supplement", "liquid")
    assert saved["formulations"][0]["npk"] is None
    assert saved["formulations"][0]["label_directions"] == []


def test_mobile_product_needs_required_fields(provider, client):
    posts = []

    def handle(route, path, forward):
        if path == "/products" and route.request.method == "POST":
            posts.append(route.request.post_data_json)
        return False

    with sync_playwright() as pw:
        browser, page = open_mobile(pw, signed_in_gateway(provider, handle))
        page.get_by_role("button", name="Add product").click()
        sheet = page.get_by_role("dialog")
        sheet.get_by_label("Brand").fill("   ")
        sheet.get_by_label("Name").fill("Silica")
        sheet.get_by_role("radio", name="Supplement").check()
        sheet.get_by_role("button", name="Save product").click()
        expect(sheet.get_by_role("status")).to_have_text("Fill in brand and form.")
        expect(sheet).to_be_visible()
        page.wait_for_timeout(300)
        browser.close()
    assert posts == []
    assert client.get("/products").json() == []


def test_mobile_product_double_tap_saves_once(provider, client):
    gateway, held = holding_gateway(provider, {"/products"})
    with sync_playwright() as pw:
        browser, page = open_mobile(pw, gateway)
        page.get_by_role("button", name="Add product").click()
        sheet = page.get_by_role("dialog")
        sheet.get_by_label("Brand").fill("Acme")
        sheet.get_by_label("Name").fill("Silica")
        sheet.get_by_role("radio", name="Supplement").check()
        sheet.get_by_role("radio", name="Liquid").check()
        save = sheet.get_by_role("button", name="Save product")
        save.click()
        save.click(force=True)
        expect(save).to_be_disabled()
        page.wait_for_timeout(300)
        assert len(held) == 1
        route, reply = held.pop()
        route.fulfill(**reply)
        expect(product_rows(page)).to_have_count(1)
        page.wait_for_timeout(300)
        assert held == []
        browser.close()
    assert len(client.get("/products").json()) == 1


SILICA = {"brand": "Acme", "name": "Silica", "role": "supplement", "physical_form": "liquid"}


def test_mobile_product_rejection(provider, client):
    existing = client.post("/products", json=SILICA).json()
    with sync_playwright() as pw:
        browser, page = open_mobile(pw, signed_in_gateway(provider))
        page.get_by_role("button", name="Add product").click()
        sheet = page.get_by_role("dialog")
        sheet.get_by_label("Brand").fill("acme")
        sheet.get_by_label("Name").fill("SILICA")
        sheet.get_by_role("radio", name="Supplement").check()
        sheet.get_by_role("radio", name="Liquid").check()
        sheet.get_by_role("button", name="Save product").click()
        status = sheet.get_by_role("status")
        expect(status).to_contain_text("Not saved")
        expect(status).to_contain_text("already exists")
        expect(sheet.get_by_label("Name")).to_have_value("SILICA")
        expect(sheet.get_by_role("button", name="Save product")).to_be_enabled()
        expect(product_rows(page)).to_have_count(1)

        # An edit the server refuses: renaming Grow onto the existing Silica.
        sheet.get_by_role("button", name="Close").click()
        grow = client.post("/products", json=SILICA | {"name": "Grow"}).json()
        page.reload()
        product_rows(page).filter(has_text="Grow").click()
        sheet.get_by_label("Name").fill("Silica")
        sheet.get_by_role("button", name="Save product").click()
        expect(status).to_contain_text("Not saved")
        expect(status).to_contain_text("already exists")
        expect(sheet.get_by_label("Name")).to_have_value("Silica")
        expect(product_rows(page).filter(has_text="Grow")).to_have_count(1)
        browser.close()
    assert client.get("/products").json() == [grow, existing]


def test_mobile_basic_edit_keeps_label_data(provider, client, product):
    target = client.post("/products", json=product).json()
    other = client.post("/products", json=SILICA).json()
    with sync_playwright() as pw:
        browser, page = open_mobile(pw, signed_in_gateway(provider))
        product_rows(page).filter(has_text="Foliage-Pro").click()
        sheet = page.get_by_role("dialog")
        expect(sheet.get_by_label("Brand")).to_have_value("Dyna-Gro")
        expect(sheet.get_by_role("radio", name="Fertilizer")).to_be_checked()
        expect(sheet.get_by_role("radio", name="Liquid")).to_be_checked()
        expect(sheet.get_by_label("Notes")).to_have_value("Urea-free.")
        sheet.get_by_label("Name").fill("Foliage-Pro 9-3-6")
        sheet.get_by_label("Notes").fill("Shake well.")
        sheet.get_by_role("button", name="Save product").click()
        expect(sheet).to_be_hidden()
        expect(product_rows(page).filter(has_text="Foliage-Pro 9-3-6")).to_have_count(1)
        expect(product_rows(page)).to_have_count(2)
        browser.close()
    edited = client.get(f"/products/{target['id']}").json()
    assert (edited["name"], edited["notes"]) == ("Foliage-Pro 9-3-6", "Shake well.")
    assert edited["formulations"] == target["formulations"]  # same ID, NPK and directions
    assert client.get(f"/products/{other['id']}").json() == other


def test_mobile_legacy_product_needs_form(provider, client, isolated_engine):
    with Session(isolated_engine) as session:
        legacy = Product(brand="Acme", name="Silica", role="supplement", physical_form=None)
        legacy.formulations = [ProductFormulation()]
        session.add(legacy)
        session.commit()
        legacy_id = legacy.id
    with sync_playwright() as pw:
        browser, page = open_mobile(pw, signed_in_gateway(provider))
        product_rows(page).filter(has_text="Silica").click()
        sheet = page.get_by_role("dialog")
        expect(sheet.get_by_role("radio", name="Supplement")).to_be_checked()
        for form in ("Liquid", "Soluble powder", "Granules"):
            expect(sheet.get_by_role("radio", name=form)).not_to_be_checked()
        sheet.get_by_role("button", name="Save product").click()
        expect(sheet.get_by_role("status")).to_have_text("Fill in form.")
        sheet.get_by_role("radio", name="Soluble powder").check()
        sheet.get_by_role("button", name="Save product").click()
        expect(sheet).to_be_hidden()
        expect(product_rows(page).first).to_contain_text("Acme · Supplement · soluble powder")
        browser.close()
    saved = client.get(f"/products/{legacy_id}").json()
    assert (saved["role"], saved["physical_form"]) == ("supplement", "soluble_powder")


# W09: a save whose reply is lost may have happened; only a refusal is "Not saved".
def test_mobile_product_lost_reply(provider, client):
    def handle(route, path, forward):
        if path == "/products" and route.request.method == "POST":
            forward(route)  # the server saves the product
            route.abort()  # but the reply never reaches the phone
            return True
        return False

    with sync_playwright() as pw:
        browser, page = open_mobile(pw, signed_in_gateway(provider, handle))
        page.get_by_role("button", name="Add product").click()
        sheet = page.get_by_role("dialog")
        sheet.get_by_label("Brand").fill("Acme")
        sheet.get_by_label("Name").fill("Silica")
        sheet.get_by_role("radio", name="Supplement").check()
        sheet.get_by_role("radio", name="Liquid").check()
        sheet.get_by_role("button", name="Save product").click()
        status = sheet.get_by_role("status")
        expect(status).to_have_text("Not confirmed. Reload to check whether it was saved.")
        browser.close()
    assert [p["name"] for p in client.get("/products").json()] == ["Silica"]
