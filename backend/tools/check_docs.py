"""Check the repository's published Markdown against the local HTTP service."""
import argparse
import ast
import io
import os
import posixpath
import re
import subprocess
import sys
from contextlib import nullcontext, redirect_stdout
from copy import deepcopy
from dataclasses import dataclass
from functools import partial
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
from tools.local_access import ORIGIN, local_owner

REF = "docs/reference.md"
LEARN = "docs/learn.md"
GUIDES = "docs/guides.md"
INDEX = "docs/urls.txt"
MD = MarkdownIt("commonmark", {"html": True}).enable("table")
BASE = "http://127.0.0.1:8000"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT).decode("utf-8")


class DocError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require(condition, message, *, code="invalid-document"):
    if not condition:
        raise DocError(code, message)


def schema_type_name(schema):
    if "$ref" in schema:
        return schema["$ref"].split("/")[-1].removesuffix("-Input").removesuffix("-Output")
    if schema.get("type") == "array":
        return f"list[{schema_type_name(schema['items'])}]"
    return schema.get("type", "object")


def parameter_signature(parameter):
    presence = "required" if parameter.get("required") else "optional"
    return ":".join([parameter["in"], parameter["name"], schema_type_name(parameter["schema"]), presence])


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
                ref = schema_type_name(body["multipart/form-data"]["schema"])
                fields = spec["components"]["schemas"][ref]["properties"]
                request = ",".join(k + ("[]" if v["type"] == "array" else "")
                                   for k, v in fields.items())
            elif body:
                request = schema_type_name(body["application/json"]["schema"])
            if body:
                presence = "required" if op["requestBody"].get("required", False) else "optional"
                request = f"{request}:{presence}"
            status, response = next((k, v) for k, v in op["responses"].items()
                                    if k.startswith("2"))
            output = schema_type_name(response["content"]["application/json"]["schema"]) if "content" in response else "-"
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
    from app.core.config import DEFAULT_TIMEZONE, LABEL_MODEL
    defaults = {"DATABASE_URL": "sqlite:///" + database.DEFAULT_DB_PATH.name,
                "ANTHROPIC_API_KEY": "required-for-reader", "LABEL_MODEL": LABEL_MODEL,
                "WORKSPACE_TIMEZONE": DEFAULT_TIMEZONE}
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

    def sections(self, tag):
        headings = [h for h in self.headings.values() if h.tag == tag]
        for index, heading in enumerate(headings):
            end = headings[index + 1].line if index + 1 < len(headings) else sys.maxsize
            yield heading, end

    def examples(self, start, end, kind):
        return [b.code for b in self.blocks if start < b.line < end and b.kind == kind]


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
                        f"{path}:{line} broken link {target}", code="broken-link")
    return parsed, urls


def check_entries(parsed):
    contracts_by_name = contracts()
    reference = parsed[REF]
    entries = list(reference.sections("h2"))
    require(all(h.tag in {"h1", "h2"} for h in reference.headings.values()), "coverage: unexpected heading")
    names = [h.title for h, _ in entries]
    require(len(reference.blocks) == len(entries), "coverage: expected one contract per entry")
    missing = contracts_by_name.keys() - set(names)
    extra = set(names) - contracts_by_name.keys()
    require(not missing, f"Missing entries: {sorted(missing)}", code="entry-missing")
    require(not extra, f"Unknown entries: {sorted(extra)}", code="entry-extra")
    require(len(names) == len(set(names)), "Duplicate entry heading", code="entry-duplicate")
    for heading, end in entries:
        name, start = heading.title, heading.line
        signatures = reference.examples(start, end, "contract")
        require(signatures == [contracts_by_name[name]], f"{REF}:{start} expected {contracts_by_name[name]}", code="signature")
        require(any(start < line < end and (resolve(REF, link) or "").startswith(LEARN + "#")
                    for line, link in reference.links), f"{REF}:{start} needs Learn link", code="learn-link")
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
                    require(dest == REF + "#" + slug(name), f"{path}:{line} link {name}", code="operation-link")
            if path != LEARN and text not in names:
                for term, home in terms.items():
                    if re.search(r"\b" + re.escape(term) + r"s?\b", text, re.I):
                        require(dest == home, f"{path}:{line} link concept {term}", code="concept-link")


def require_example(page, start, end, location):
    require(any(page.examples(start, end, "python")), f"{location} missing runnable example", code="missing-example")


def check_tasks(parsed):
    guide = parsed[GUIDES]
    tasks = list(guide.sections("h2"))
    require(tasks, "missing guide tasks")
    for heading, end in tasks:
        require_example(guide, heading.line, end, f"{GUIDES}:{heading.line}")
    readme = parsed["README.md"]
    start = readme.headings["quick-start"].line
    end = readme.headings["project"].line
    require_example(readme, start, end, "README.md:quick-start")


def check_origin(expected, request):
    require(str(request.url).startswith(expected + "/"), f"wrong example origin: {request.url}", code="wrong-origin")


def run_examples(parsed):
    check_tasks(parsed)

    def offline():
        raise ValueError("live reader disabled")

    # Windows needs a socket pair to start each client's event loop.
    # Start both before denying network connections to the examples.
    with (
        patch.dict(app.dependency_overrides, {get_anthropic_client: offline}),
        TestClient(app, base_url=BASE) as client,
        local_owner() as demo,
        redirect_stdout(io.StringIO()),
        patch("httpx.get", client.get),
        patch("httpx.post", client.post),
        patch("tools.local_access.local_owner", return_value=nullcontext(demo)),
        patch("socket.socket.connect", side_effect=ValueError("network disabled")),
    ):
        client.event_hooks["request"].append(partial(check_origin, BASE))
        demo.event_hooks["request"].append(partial(check_origin, ORIGIN))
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
                except DocError:
                    raise
                except Exception as exc:
                    raise DocError("example", f"{location} example: {exc}") from exc


def check(pages, previous):
    for page in ("README.md", REF, LEARN, GUIDES):
        require(page in pages, f"missing documentation section: {page}")
    parsed, urls = check_pages(pages)
    require(previous <= urls, f"removed URLs: {sorted(previous - urls)}", code="removed-url")
    check_entries(parsed)
    run_examples(parsed)
    return urls


def expect_failure(label, pages, previous, reason):
    try:
        check(pages, previous)
    except DocError as exc:
        require(reason == exc.code, f"{label}: expected {reason}, got {exc.code}: {exc}")
    else:
        raise ValueError(f"surviving mutation: {label}")


@dataclass(frozen=True, kw_only=True)
class TextMutation:
    label: str
    path: str
    old: str
    new: str
    reason: str


def mutations(pages, urls):
    detected = []

    def verify(label, changed, reason, previous=None):
        expect_failure(label, changed, previous or set(), reason)
        detected.append(label)

    # Use a complete unlinked entry so neither link nor block-count checks mask coverage.
    reference = pages[REF]
    title = "DELETE /products/{product_id}"
    lines = reference.splitlines(keepends=True)
    sections = parse(REF, reference).sections("h2")
    heading, end = next((h, end) for h, end in sections if h.title == title)
    entry = "".join(lines[heading.line - 1:end - 1])
    extended = reference.rstrip() + "\n\n"
    verify("missing", {**pages, REF: reference.replace(entry, "", 1)}, "entry-missing")
    verify("extra", {**pages, REF: extended + entry.replace(title, "DELETE /retired")}, "entry-extra")
    verify("duplicate", {**pages, REF: extended + entry}, "entry-duplicate")

    cases = [
        TextMutation(label="port", path="README.md", old="8000/health",
                     new="8888/health", reason="wrong-origin"),
        TextMutation(label="guide origin", path=GUIDES, old='client.post("/products"',
                     new='client.post("https://elsewhere.example.test/products"', reason="wrong-origin"),
        TextMutation(label="heading", path=GUIDES, old="# Guides",
                     new="# Guides\n\n### Call `GET /health`", reason="operation-link"),
        TextMutation(label="HTML", path=LEARN, old="# Learn",
                     new="# Learn\n\n<a href='missing.md'>link</a>", reason="broken-link"),
        TextMutation(label="bad payload", path="docs/product.md", old='"npk":',
                     new='"unknown":', reason="example"),
        TextMutation(label="bad example", path="README.md", old='== {"status": "ok"}',
                     new="== {}", reason="example"),
        TextMutation(label="signature", path=REF, old="200 object",
                     new="201 object", reason="signature"),
        TextMutation(label="operation", path=LEARN, old="[`GET /health`](reference.md#get-health)",
                     new="`GET /health`", reason="operation-link"),
        TextMutation(label="concept", path=GUIDES, old="[Product](learn.md#product)",
                     new="Product", reason="concept-link"),
        TextMutation(label="return link", path=REF, old="(learn.md#health-check)",
                     new="(learn.md)", reason="learn-link"),
        TextMutation(label="page", path=GUIDES, old="(learn.md#product)",
                     new="(gone.md)", reason="broken-link"),
        TextMutation(label="fragment", path=GUIDES, old="(learn.md#product)",
                     new="(learn.md#gone)", reason="broken-link"),
    ]
    for case in cases:
        require(case.old in pages[case.path], f"missing mutation target: {case.label}")
        changed = pages[case.path].replace(case.old, case.new, 1)
        verify(case.label, {**pages, case.path: changed}, case.reason)
    alias = '<a name="testing"></a>'
    require(alias in pages["README.md"], "missing alias fixture")
    no_alias = pages["README.md"].replace(alias, "", 1)
    verify("alias", {**pages, "README.md": no_alias}, "removed-url", urls)
    # A historical-only page isolates URL retention from current navigation links.
    history = urls | {"docs/retired-fixture.md"}
    verify("page deletion", pages, "removed-url", history)
    without_last = pages[GUIDES].rsplit("```python", 1)[0]
    verify("missing guide example", {**pages, GUIDES: without_last}, "missing-example")
    for field in ("type", "required", "optional body"):
        spec = deepcopy(app.openapi())
        if field == "optional body":
            spec["paths"]["/products"]["post"]["requestBody"]["required"] = False
            reason = "signature"
        else:
            param = spec["paths"]["/products/{product_id}"]["get"]["parameters"][0]
            if field == "type":
                param["schema"]["type"] = "string"
            else:
                param["required"] = False
            reason = "signature"
        with patch.object(app, "openapi", return_value=spec):
            verify(field, pages, reason)
    print(f"{len(detected)} negative checks passed")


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
