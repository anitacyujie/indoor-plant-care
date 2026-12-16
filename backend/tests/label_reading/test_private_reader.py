"""Private installations never send a label image to the external reader."""

import base64

import pytest

from app.label_reading.reader import get_anthropic_client
from app.main import app
from fake_anthropic import FakeClient, response

PHOTO = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


@pytest.mark.parametrize("identity", ["private_client", "client"], ids=["anonymous", "owner"])
def test_reader_isolation(request, identity):
    browser = request.getfixturevalue(identity)
    reader = FakeClient(response())
    app.dependency_overrides[get_anthropic_client] = lambda: reader
    result = browser.post("/products/draft", files={"photos": ("label.png", PHOTO, "image/png")})
    assert reader.requests == []
    assert result.status_code in (401, 403, 404, 405)
