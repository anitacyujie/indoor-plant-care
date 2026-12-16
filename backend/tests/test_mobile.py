"""A mobile browser talking to the private app behind a simulated Access gateway."""

from pathlib import Path
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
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
        unavailable = True
        page.reload()
        retry = page.get_by_role("button", name="Retry")
        expect(retry).to_be_visible()
        expect(page.locator("body")).not_to_contain_text("Your catalogue is empty")
        unavailable = False
        retry.click()
        expect(page.get_by_text(product["name"])).to_be_visible()
        expect(page.get_by_text(medium["name"])).to_be_visible()
        expect(page.locator("body")).not_to_contain_text("Demo")
        page.reload()
        expect(page.get_by_text(product["name"])).to_be_visible()
        token = provider.assertion(exp=1)
        page.reload()
        expect(enter).to_be_visible()
        expect(page.locator("body")).not_to_contain_text(product["name"])
        token = provider.assertion()
        enter.click()
        page.get_by_role("button", name="Sign out").click()
        expect(page.get_by_text("Signed out of Access")).to_be_visible()
        page.go_back()
        expect(page.get_by_text("Google")).to_be_visible()
        expect(page.locator("body")).not_to_contain_text(product["name"])
        browser.close()
