"""Exercise real Git baselines with disposable Markdown and a regenerated inventory."""
import os
import sys
from unittest.mock import patch

import pytest


@pytest.mark.parametrize("indexed", [False, True], ids=["markdown", "inventory"])
@pytest.mark.parametrize("removed", ["retired.md", "README.md#old"], ids=["page", "alias"])
def test_base_check_rejects_removed_url_after_inventory_regeneration(tmp_path, monkeypatch, indexed, removed):
    # The CLI configures offline examples at import. Keep the test environment intact.
    with patch.dict(os.environ):
        from tools import check_docs as docs

    # Pre-commit can export the parent repository's index and working directory.
    for key in list(os.environ):
        if key.startswith("GIT_"):
            monkeypatch.delenv(key)
    monkeypatch.setattr(docs, "ROOT", tmp_path)
    # Small URL fixtures have no API contracts or runnable examples.
    monkeypatch.setattr(docs, "check_entries", lambda parsed: None)
    monkeypatch.setattr(docs, "run_examples", lambda parsed: None)

    def run(*args):
        monkeypatch.setattr(sys, "argv", ["check_docs.py", *args])
        docs.main()

    def git(*args):
        return docs.git(*args).strip()

    git("init", "--quiet")
    for path in (docs.LEARN, docs.REF, docs.GUIDES, "README.md"):
        page = tmp_path / path
        page.parent.mkdir(exist_ok=True)
        page.write_text("# Fixture\n", encoding="utf-8")
    git("add", ".")
    current = git("write-tree")
    retired = tmp_path / "retired.md"
    readme = tmp_path / "README.md"
    if removed == "retired.md":
        retired.write_text("# Retired\n", encoding="utf-8")
    else:
        readme.write_text('# Fixture\n\n<a name="old"></a>\n', encoding="utf-8")
    git("add", ".")
    index = tmp_path / docs.INDEX
    run("--write")
    assert removed in index.read_text(encoding="utf-8").splitlines()
    if indexed:
        git("add", docs.INDEX)
    base = git("write-tree")
    run("--base", base)

    # Replace only the temporary Git index and fixture files with the smaller revision.
    git("read-tree", current)
    readme.write_text("# Fixture\n", encoding="utf-8")
    index.write_text("", encoding="utf-8")
    run("--write")
    assert removed not in index.read_text(encoding="utf-8").splitlines()
    with pytest.raises(ValueError, match="removed URLs") as error:
        run("--base", base)
    assert removed in str(error.value)
