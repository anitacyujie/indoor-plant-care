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
from copy import deepcopy
from dataclasses import dataclass
from html.parser import HTMLParser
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


def parameter_signature(parameter):
    presence = "required" if parameter.get("required") else "optional"
    return ":".join([parameter["in"], parameter["name"], shape(parameter["schema"]), presence])


def http_contracts():
    spec = app.openapi()
    result = {}
    for path, operations in spec["paths"].items():
        for method, op in operations.items():
            if method not in {"get", "put", "post", "delete", "patch", "options", "head", "trace"}:
                continue
            parameters = {(p["in"], p["name"]): p for p in
                          operations.get("parameters", []) + op.get("parameters", [])}
            inputs = [parameter_signature(parameters[key]) for key in sorted(parameters)]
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
            if body:
                presence = "required" if op["requestBody"].get("required", False) else "optional"
                request = f"{request}:{presence}"
            status, response = next((k, v) for k, v in op["responses"].items()
                                    if k.startswith("2"))
            output = shape(response["content"]["application/json"]["schema"]) if "content" in response else "-"
            result[name] = " ".join([name, *inputs, request, status, output])

    return result


def config_contracts():
    result = {}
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


def contracts():
    return http_contracts() | config_contracts()


@dataclass
class Heading:
    title: str
    line: int
    tag: str


@dataclass
class CodeBlock:
    line: int
    kind: str
    code: str


@dataclass
class Prose:
    line: int
    text: str
    target: str | None


@dataclass
class Page:
    headings: dict[str, Heading]
    blocks: list[CodeBlock]
    links: list[tuple[int, str]]
    prose: list[Prose]
    urls: set[str]


def slug(text):
    return re.sub(r"[^\w -]", "", text.lower()).replace(" ", "-")


class HtmlDestinations(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.aliases = set()

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key in {"href", "src"} and value is not None:
                self.links.append((self.line + self.getpos()[0] - 1, value))
            elif value and (key == "id" or (tag == "a" and key == "name")):
                self.aliases.add(value)

    def read(self, content, line):
        self.reset()
        self.line = line
        self.feed(content)
        self.close()


def parse(path, text):
    tokens = MD.parse(text)
    headings, blocks, links, prose = {}, [], [], []
    html = HtmlDestinations()
    for i, token in enumerate(tokens):
        line = token.map[0] + 1 if token.map else 0
        if token.type == "heading_open":
            title = "".join(c.content for c in tokens[i+1].children if c.type in ("text", "code_inline"))
            anchor = slug(title)
            suffix = 0
            while anchor in headings:
                suffix += 1
                anchor = f"{slug(title)}-{suffix}"
            headings[anchor] = Heading(title, line, token.tag)
        if token.type in ("fence", "code_block"):
            blocks.append(CodeBlock(line, token.info.strip(), token.content.strip()))
        if token.type == "html_block":
            html.read(token.content, line)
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
                html.read(child.content, line)
            elif child.type in ("code_inline", "text"):
                prose.append(Prose(line, child.content, target))
    links.extend(html.links)
    aliases = html.aliases
    require(not aliases.intersection(headings), f"{path}: conflicting alias")
    urls = {path} | {f"{path}#{s}" for s in set(headings) | aliases}
    return Page(headings, blocks, links, prose, urls)


def resolve(path, link):
    url = urlsplit(link)
    if url.scheme or url.netloc:
        return None
    page = unquote(url.path)
    name = posixpath.normpath(posixpath.join(posixpath.dirname(path), page)) if page else path
    return name + ("#" + unquote(url.fragment) if url.fragment else "")


def check_pages(pages):
    parsed = {p: parse(p, t) for p, t in pages.items()}
    urls = set().union(*(data.urls for data in parsed.values()))
    for path, page in parsed.items():
        for line, target in page.links:
            url = resolve(path, target)
            if url and url not in urls:
                require("#" not in url and not url.endswith(".md") and
                        (ROOT / url).resolve().is_relative_to(ROOT) and (ROOT / url).is_file(),
                        f"{path}:{line} broken link {target}")
    return parsed, urls


def check_entries(parsed):
    contracts_by_name = contracts()
    reference = parsed[REF]
    entries = [(h.title, h.line) for h in reference.headings.values() if h.tag != "h1"]
    names = [name for name, _ in entries]
    require(len(reference.blocks) == len(entries), "coverage: expected one contract per entry")
    diff = set(names) ^ contracts_by_name.keys()
    require(not diff and len(names) == len(set(names)), f"coverage: {diff} or duplicate heading")
    for (name, start), (_, end) in zip(entries, entries[1:] + [("", sys.maxsize)]):
        signatures = [block.code for block in reference.blocks
                      if start < block.line < end and block.kind == "contract"]
        require(signatures == [contracts_by_name[name]], f"{REF}:{start} expected {contracts_by_name[name]}")
        require(any(start < line < end and (resolve(REF, link) or "").startswith(LEARN + "#")
                    for line, link in reference.links), f"{REF}:{start} needs Learn link")
    terms = {h.title: LEARN + "#" + anchor for anchor, h in parsed[LEARN].headings.items()
             if h.tag != "h1"}
    for path in (LEARN, GUIDES, "README.md"):
        for span in parsed[path].prose:
            line, text = span.line, span.text
            if path == "README.md" and line >= parsed[path].headings["project"].line:
                continue
            dest = resolve(path, span.target) if span.target else None
            for name in names:
                if re.search(r"(?<!\w)" + re.escape(name) + r"(?![\w/])", text):
                    require(dest == REF + "#" + slug(name), f"{path}:{line} link {name}")
            if path != LEARN and text not in names:
                for term, home in terms.items():
                    if re.search(r"\b" + re.escape(term) + r"s?\b", text, re.I):
                        require(dest == home, f"{path}:{line} link concept {term}")


def require_example(page, start, end, location):
    require(any(start < block.line < end and block.kind == "python" and block.code
                for block in page.blocks), f"{location} missing runnable example")


def check_tasks(parsed):
    guide = parsed[GUIDES]
    starts = [h.line for h in guide.headings.values() if h.tag == "h2"]
    require(starts, "missing guide tasks")
    for start, end in zip(starts, starts[1:] + [sys.maxsize]):
        require_example(guide, start, end, f"{GUIDES}:{start}")
    readme = parsed["README.md"]
    start = readme.headings["quick-start"].line
    end = readme.headings["project"].line
    require_example(readme, start, end, "README.md:quick-start")


def check_origin(request):
    require(str(request.url).startswith(BASE + "/"), f"wrong example origin: {request.url}")


def run_examples(parsed):
    check_tasks(parsed)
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
                client.event_hooks["request"].append(check_origin)
                with patch("httpx.get", client.get), patch("httpx.post", client.post), \
                        patch("socket.socket.connect", side_effect=ValueError("network disabled")):
                    for path, page in parsed.items():
                        for block in page.blocks:
                            kind, code = block.kind, block.code
                            location = f"{path}:{block.line}"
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


def expect_failure(label, pages, previous, reason):
    try:
        check(pages, previous)
    except ValueError as exc:
        require(reason in str(exc), f"{label}: unexpected failure {exc}")
    else:
        raise ValueError(f"surviving mutation: {label}")


def mutations(pages, urls):
    cases = [
        ("port", "README.md", "8000/health", "8888/health", "wrong example origin"),
        ("heading", GUIDES, "# Guides", "# Guides\n\n### Call `GET /health`", "link GET"),
        ("HTML", LEARN, "# Learn", "# Learn\n\n<a href='missing.md'>link</a>", "broken link"),
        ("bad payload", "docs/product.md", '"npk":', '"unknown":', "example:"),
        ("bad example", "README.md", '== {"status": "ok"}', "== {}", "example:"),
        ("signature", REF, "200 object", "201 object", "expected"),
        ("missing", REF, "## DELETE /products/{product_id}", "Deleted", "coverage"),
        ("extra", REF, "# Reference", "# Reference\n\n## Stale", "coverage"),
        ("duplicate", REF, "# Reference", "# Reference\n\n## GET /health", "coverage"),
        ("operation", LEARN, "[`GET /health`](reference.md#get-health)", "`GET /health`", "link GET"),
        ("concept", GUIDES, "[Product](learn.md#product)", "Product", "link concept"),
        ("return link", REF, "(learn.md#health-check)", "(learn.md)", "needs Learn"),
        ("page", GUIDES, "(learn.md#product)", "(gone.md)", "broken link"),
        ("fragment", GUIDES, "(learn.md#product)", "(learn.md#gone)", "broken link"),
    ]
    for label, path, old, new, reason in cases:
        require(old in pages[path], f"missing mutation target: {label}")
        changed = pages[path].replace(old, new, 1)
        expect_failure(label, {**pages, path: changed}, set(), reason)
    alias = '<a name="testing"></a>'
    require(alias in pages["README.md"], "missing alias fixture")
    no_alias = pages["README.md"].replace(alias, "", 1)
    expect_failure("alias", {**pages, "README.md": no_alias}, urls, "removed URLs")
    # A historical-only page isolates URL retention from current navigation links.
    history = urls | {"docs/retired-fixture.md"}
    expect_failure("page deletion", pages, history, "removed URLs")
    without_last = pages[GUIDES].rsplit("```python", 1)[0]
    expect_failure("missing guide example", {**pages, GUIDES: without_last}, set(),
                   "missing runnable example")
    for field in ("type", "required"):
        spec = deepcopy(app.openapi())
        param = spec["paths"]["/products/{product_id}"]["get"]["parameters"][0]
        if field == "type":
            param["schema"]["type"] = "string"
        else:
            param["required"] = False
        with patch.object(app, "openapi", return_value=spec):
            expect_failure(field, pages, set(), "expected GET /products/{product_id}")
    spec = deepcopy(app.openapi())
    spec["paths"]["/products"]["post"]["requestBody"]["required"] = False
    with patch.object(app, "openapi", return_value=spec):
        expect_failure("optional body", pages, set(), "expected POST /products ")
    print(f"{len(cases)+6} negative checks passed")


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
                    previous.update(parse(path, git("show", args.base + ":" + path)).urls)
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
