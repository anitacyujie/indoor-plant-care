"""Check the repository's published Markdown against the local HTTP service."""
import argparse
import ast
import io
import os
import posixpath
import re
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))
os.environ.update(PYTHON_DOTENV_DISABLED="1", DATABASE_URL="sqlite:///:memory:")
for key in ("ANTHROPIC_API_KEY", "LABEL_MODEL"):
    os.environ.pop(key, None)

from fastapi.testclient import TestClient
from app.main import app
from app.core import database
from app.products.schemas import ProductCreate
from app.label_reading.reader import get_anthropic_client

REF = "docs/reference.md"
LEARN = "docs/learn.md"
GUIDES = "docs/guides.md"
INDEX = "docs/urls.txt"
MD = MarkdownIt("commonmark", {"html": True}).enable("table")
ALIAS = re.compile(r'<a name="([^"]+)">')
BASE = "http://127.0.0.1:8000"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT).decode("utf-8")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def shape(schema):
    if "$ref" in schema:
        return schema["$ref"].split("/")[-1].removesuffix("-Input").removesuffix("-Output")
    if schema.get("type") == "array":
        return f"list[{shape(schema['items'])}]"
    return schema.get("type", "object")


def contracts():
    spec = app.openapi()
    result = {}
    for path, operations in spec["paths"].items():
        for method, op in operations.items():
            name = f"{method.upper()} {path}"
            body = op.get("requestBody", {}).get("content", {})
            request = "-"
            if "multipart/form-data" in body:
                ref = shape(body["multipart/form-data"]["schema"])
                fields = spec["components"]["schemas"][ref]["properties"]
                request = ",".join(k + ("[]" if v["type"] == "array" else "")
                                   for k, v in fields.items())
            elif body:
                request = shape(body["application/json"]["schema"])
            status, response = next((k, v) for k, v in op["responses"].items()
                                    if k.startswith("2"))
            output = shape(response["content"]["application/json"]["schema"]) if "content" in response else "-"
            result[name] = f"{name} {request} {status} {output}"

    # The provider SDK owns its credential. Application settings live in Python.
    settings = {line.split("=")[0] for line in (BACKEND / ".env.example").read_text().splitlines()
                if re.match(r"^[A-Z_]+=", line)}
    for file in (BACKEND / "app").rglob("*.py"):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and ast.unparse(node.func) in {"os.environ.get", "os.getenv"}:
                settings.add(ast.literal_eval(node.args[0]))
    from app.core.config import LABEL_MODEL
    defaults = {"DATABASE_URL": "sqlite:///" + database.DEFAULT_DB_PATH.name,
                "ANTHROPIC_API_KEY": "required-for-reader", "LABEL_MODEL": LABEL_MODEL}
    for key in settings:
        result[key] = f"{key} {defaults.get(key, 'unset')}"
    return result


def slug(text):
    return re.sub(r"[^\w -]", "", text.lower()).replace(" ", "-")


def parse(path, text):
    tokens = MD.parse(text)
    headings, aliases, blocks, links, prose = {}, set(), [], [], []
    for i, token in enumerate(tokens):
        line = token.map[0] + 1 if token.map else 0
        if token.type == "heading_open":
            title = "".join(c.content for c in tokens[i+1].children if c.type in ("text", "code_inline"))
            anchor = slug(title)
            suffix = 0
            while anchor in headings:
                suffix += 1
                anchor = f"{slug(title)}-{suffix}"
            headings[anchor] = (title, line, token.tag)
        if token.type in ("fence", "code_block"):
            blocks.append((line, token.info.strip(), token.content.strip()))
        if token.type == "html_block":
            aliases.update(ALIAS.findall(token.content))
            links.extend((line, s) for s in re.findall(r'(?:href|src)="([^"]+)"', token.content))
        if token.type != "inline":
            continue
        target = None
        for child in token.children:
            if child.type == "link_open":
                target = child.attrGet("href")
                links.append((line, target))
            elif child.type == "link_close":
                target = None
            elif child.type == "image":
                links.append((line, child.attrGet("src")))
            elif child.type == "html_inline":
                aliases.update(ALIAS.findall(child.content))
                links.extend((line, s) for s in re.findall(r'(?:href|src)="([^"]+)"', child.content))
            elif child.type in ("code_inline", "text") and tokens[i-1].type != "heading_open":
                prose.append((line, child.content, target))
    require(not aliases.intersection(headings), f"{path}: conflicting alias")
    urls = {path} | {f"{path}#{s}" for s in set(headings) | aliases}
    return headings, blocks, links, prose, urls


def resolve(path, link):
    url = urlsplit(link)
    if url.scheme or url.netloc:
        return None
    page = unquote(url.path)
    name = posixpath.normpath(posixpath.join(posixpath.dirname(path), page)) if page else path
    return name + ("#" + unquote(url.fragment) if url.fragment else "")


def check_pages(pages):
    parsed = {p: parse(p, t) for p, t in pages.items()}
    urls = set().union(*(data[4] for data in parsed.values()))
    for path, (_, _, links, _, _) in parsed.items():
        for line, target in links:
            url = resolve(path, target)
            if url and url not in urls:
                require("#" not in url and not url.endswith(".md") and
                        (ROOT / url).resolve().is_relative_to(ROOT) and (ROOT / url).is_file(),
                        f"{path}:{line} broken link {target}")
    return parsed, urls


def check_entries(parsed):
    contracts_by_name = contracts()
    headings, blocks, links, _, _ = parsed[REF]
    entries = [(title, line) for title, line, tag in headings.values() if tag != "h1"]
    names = [name for name, _ in entries]
    require(len(blocks) == len(entries), "coverage: expected one contract per entry")
    diff = set(names) ^ contracts_by_name.keys()
    require(not diff and len(names) == len(set(names)), f"coverage: {diff} or duplicate heading")
    for (name, start), (_, end) in zip(entries, entries[1:] + [("", sys.maxsize)]):
        signatures = [code for line, kind, code in blocks if start < line < end and kind == "contract"]
        require(signatures == [contracts_by_name[name]], f"{REF}:{start} expected {contracts_by_name[name]}")
        require(any(start < line < end and (resolve(REF, link) or "").startswith(LEARN + "#")
                    for line, link in links), f"{REF}:{start} needs Learn link")
    terms = {title: LEARN + "#" + anchor for anchor, (title, _, tag) in parsed[LEARN][0].items()
             if tag != "h1"}
    for path in (LEARN, GUIDES, "README.md"):
        for line, text, target in parsed[path][3]:
            if path == "README.md" and line >= parsed[path][0]["project"][1]:
                continue
            dest = resolve(path, target) if target else None
            for name in names:
                if re.search(r"(?<!\w)" + re.escape(name) + r"(?![\w/])", text):
                    require(dest == REF + "#" + slug(name), f"{path}:{line} link {name}")
            if path != LEARN and text not in names:
                for term, home in terms.items():
                    if re.search(r"\b" + re.escape(term) + r"s?\b", text, re.I):
                        require(dest == home, f"{path}:{line} link concept {term}")


def run_examples(parsed):
    with tempfile.TemporaryDirectory() as tmp:
        engine = database.create_db_engine("sqlite:///" + Path(tmp, "test.db").as_posix())
        database.Base.metadata.create_all(engine)

        def session():
            with database.Session(engine) as db:
                yield db

        def offline():
            raise ValueError("live reader disabled")

        app.dependency_overrides.update({database.get_session: session, get_anthropic_client: offline})
        try:
            with TestClient(app, base_url=BASE) as client, redirect_stdout(io.StringIO()):
                with patch("httpx.get", client.get), patch("httpx.post", client.post), \
                        patch("socket.socket.connect", side_effect=ValueError("network disabled")):
                    for path, (_, blocks, _, _, _) in parsed.items():
                        if path in ("README.md", GUIDES):
                            require(any(kind == "python" for _, kind, _ in blocks),
                                    f"{path}: missing runnable example")
                        for line, kind, code in blocks:
                            location = f"{path}:{line}"
                            try:
                                if kind == "python":
                                    exec(compile(code, location, "exec"), {})
                                elif kind == "json" and path == "docs/product.md":
                                    ProductCreate.model_validate_json(code)
                                elif kind == "contract" and path == REF:
                                    continue  # Checked per entry above.
                                else:
                                    require(kind in {"shell", "bash", "powershell", "text"},
                                            "unknown example type")
                            except Exception as exc:
                                raise ValueError(f"{location} example: {exc}") from exc
        finally:
            app.dependency_overrides.clear()
            engine.dispose()


def check(pages, previous):
    for page in ("README.md", REF, LEARN, GUIDES):
        require(page in pages, f"missing documentation section: {page}")
    parsed, urls = check_pages(pages)
    require(previous <= urls, f"removed URLs: {sorted(previous - urls)}")
    check_entries(parsed)
    run_examples(parsed)
    return urls


def mutations(pages, urls):
    cases = [
        ("bad payload", "docs/product.md", '"npk":', '"unknown":', "example:"),
        ("bad example", "README.md", '== {"status": "ok"}', "== {}", "example:"),
        ("signature", REF, "200 object", "201 object", "expected"),
        ("missing", REF, "## DELETE /products/{product_id}", "Deleted", "coverage"),
        ("extra", REF, "# Reference", "# Reference\n\n## Stale", "coverage"),
        ("duplicate", REF, "# Reference", "# Reference\n\n## GET /health", "coverage"),
        ("operation", LEARN, "[~GET /health~](reference.md#get-health)", "~GET /health~", "link GET"),
        ("concept", GUIDES, "[Product](learn.md#product)", "Product", "link concept"),
        ("return link", REF, "(learn.md#health-check)", "(learn.md)", "needs Learn"),
        ("page", GUIDES, "(learn.md#product)", "(gone.md)", "broken link"),
        ("fragment", GUIDES, "(learn.md#product)", "(learn.md#gone)", "broken link"),
        ("alias", "README.md", '<a name="testing"></a>', "", "removed URLs"),
    ]
    for label, path, old, new, reason in cases:
        changed = pages[path].replace(old.replace("~", chr(96)), new.replace("~", chr(96)), 1)
        try:
            check({**pages, path: changed}, urls if label == "alias" else set())
        except ValueError as exc:
            require(reason in str(exc), f"{label}: unexpected failure {exc}")
        else:
            raise ValueError(f"surviving mutation: {label}")
    try:
        check({k: v for k, v in pages.items() if k != "docs/qa/tooling.md"}, urls)
    except ValueError as exc:
        require("removed URLs" in str(exc), str(exc))
    else:
        raise ValueError("surviving page deletion")
    print(f"{len(cases)+1} negative checks passed")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--mutations", action="store_true")
    parser.add_argument("--base")
    args = parser.parse_args()
    pages = {p: (ROOT / p).read_text(encoding="utf-8")
             for p in git("ls-files", "*.md").splitlines()}
    index = ROOT / INDEX
    saved = index.read_text(encoding="utf-8") if index.exists() else ""
    previous = set(saved.splitlines())
    if args.base:
        files = git("ls-tree", "-r", "--name-only", args.base).splitlines()
        if INDEX in files:
            previous.update(git("show", args.base + ":" + INDEX).splitlines())
        else:
            for path in files:
                if path.endswith(".md"):
                    previous.update(parse(path, git("show", args.base + ":" + path))[4])
    urls = check(pages, previous)
    expected = "".join(url + "\n" for url in sorted(urls))
    if args.write:
        index.write_text(expected, encoding="utf-8", newline="\n")
    require(args.write or expected == saved, "review URL changes and run --write")
    print(f"{len(pages)} pages, {len(urls)} URLs, {len(contracts())} entries passed")
    if args.mutations:
        mutations(pages, urls)


if __name__ == "__main__":
    main()
