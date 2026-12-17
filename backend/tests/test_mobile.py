"""A mobile browser talking to the private app behind a simulated Access gateway."""

import json
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi.testclient import TestClient
from freezegun import freeze_time
from playwright.sync_api import expect, sync_playwright

from app.main import app
from tools.local_access import HEADER, ORIGIN


def test_mobile_collection_states(client, provider, product, medium):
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
        supplement = {**product, "name": "Silica", "type": "additive", "npk": None}
        assert client.post("/products", json=supplement).status_code == 201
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


def open_mobile(pw, gateway):
    channel = None if Path(pw.chromium.executable_path).exists() else "chrome"
    browser = pw.chromium.launch(channel=channel)
    page = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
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
