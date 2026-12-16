"""A mobile browser talking to the private app behind a simulated Access gateway."""

from pathlib import Path
from urllib.parse import urlsplit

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
        assert any(p["type"] == "additive" for p in client.get("/products").json())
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
