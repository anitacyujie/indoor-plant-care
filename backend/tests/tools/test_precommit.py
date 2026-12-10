import pytest

from tools.precommit import find_secrets, is_forbidden_file

# Built in pieces, so this file does not itself look like it holds a secret.
FAKE_KEY = "sk-ant-" + "api03-" + "x" * 40
FAKE_PRIVATE_KEY = "-----BEGIN " + "RSA PRIVATE KEY-----"


def diff(path, *lines):
    """A minimal `git diff --unified=0` for one file."""
    return "\n".join([f"diff --git a/{path} b/{path}", f"--- a/{path}", f"+++ b/{path}", "@@ -1 +1 @@", *lines])


@pytest.mark.parametrize("path", [
    ".env",
    "backend/.env",
    "backend/.env.local",
    "backend/plant_care.db",
    "data.sqlite",
    "data.sqlite3",
])
def test_env_and_database_files_are_forbidden(path):
    assert is_forbidden_file(path)


@pytest.mark.parametrize("path", [
    "backend/.env.example",
    "backend/app/core/database.py",
    "docs/env.md",
    "backend/app/main.py",
])
def test_other_files_are_allowed(path):
    assert not is_forbidden_file(path)


def test_key_in_added_line_is_found_with_its_file():
    assert find_secrets(diff("backend/app/core/config.py", f'+KEY = "{FAKE_KEY}"')) == [
        "backend/app/core/config.py: Anthropic API key"
    ]


def test_private_key_is_found():
    assert find_secrets(diff("deploy/key.pem", f"+{FAKE_PRIVATE_KEY}")) == ["deploy/key.pem: private key"]


def test_placeholder_key_is_not_a_secret():
    assert find_secrets(diff("backend/.env.example", "+ANTHROPIC_API_KEY=sk-ant-your-key-here")) == []


def test_removed_key_is_not_reported():
    assert find_secrets(diff("backend/app/core/config.py", f'-KEY = "{FAKE_KEY}"')) == []


def test_clean_added_line_has_no_secrets():
    assert find_secrets(diff("README.md", "+Plant Care Guide")) == []


def test_each_secret_is_reported_with_its_own_file():
    two_files = diff("a.py", "+clean") + "\n" + diff("b.py", f"+{FAKE_KEY}")
    assert find_secrets(two_files) == ["b.py: Anthropic API key"]
