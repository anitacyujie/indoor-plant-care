"""Checks run before every commit: the automatable part of docs/checklist.md.

The git pre-commit hook (.githooks/pre-commit) runs this with the virtual
environment's Python; a non-zero exit refuses the commit. It can also be
run by hand from anywhere: python backend/tools/precommit.py

Checks:
1. No .env file (other than .env.example) and no database file is staged.
2. No API key or private key in the lines the commit adds.
3. The full test suite passes.

The tests run on the working tree, not only on what is staged, so commit
with no unrelated unstaged changes for the result to describe the commit.
"""

import re
import subprocess
import sys
from pathlib import Path, PurePosixPath

BACKEND = Path(__file__).resolve().parents[1]

# An Anthropic key is "sk-ant-" and about 100 more characters. Requiring 20
# lets the short placeholder in .env.example ("sk-ant-your-key-here") through.
SECRET_PATTERNS = {
    "Anthropic API key": re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}"),
    "private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
}

DATABASE_SUFFIXES = (".db", ".sqlite", ".sqlite3")


def is_forbidden_file(path: str) -> bool:
    """True for files that must never be committed: .env files and databases.

    path is as git prints it (forward slashes, relative to the repo root).
    """
    name = PurePosixPath(path).name
    if name == ".env.example":
        return False
    if name == ".env" or name.startswith(".env."):
        return True
    return name.endswith(DATABASE_SUFFIXES)


def find_secrets(diff: str) -> list[str]:
    """Secrets in the lines a diff adds, as "<file>: <kind of secret>".

    diff is the output of `git diff --cached --unified=0`. Only added lines
    ("+", not the "+++ b/<file>" header) are checked: removing a secret is fine.
    """
    found = []
    current_file = "?"
    for line in diff.splitlines():
        if line.startswith("+++ "):
            current_file = line.removeprefix("+++ ").removeprefix("b/")
        elif line.startswith("+"):
            for kind, pattern in SECRET_PATTERNS.items():
                if pattern.search(line):
                    found.append(f"{current_file}: {kind}")
    return found


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=BACKEND, capture_output=True, text=True, encoding="utf-8", check=True
    ).stdout


def check_files() -> list[str]:
    # ACMR: added, copied, modified, renamed. Deleting such a file is fine.
    staged = git("diff", "--cached", "--name-only", "--diff-filter=ACMR").splitlines()
    return [f"{path}: must not be committed" for path in staged if is_forbidden_file(path)]


def check_secrets() -> list[str]:
    return find_secrets(git("diff", "--cached", "--unified=0", "--no-color"))


def check_tests() -> list[str]:
    # sys.executable: the Python running this script, i.e. the virtual environment's.
    result = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=BACKEND)
    return [] if result.returncode == 0 else ["the test suite failed (output above)"]


CHECKS = {
    "no .env or database files staged": check_files,
    "no secrets in staged changes": check_secrets,
    "test suite passes": check_tests,
}


def main() -> int:
    failed = False
    for name, check in CHECKS.items():
        problems = check()
        # Plain ASCII: a Windows console may not be able to print symbols.
        print(f"[{'FAIL' if problems else 'PASS'}] {name}")
        for problem in problems:
            print(f"       {problem}")
        failed = failed or bool(problems)
    if failed:
        print("Commit refused. Fix the problems above (see docs/checklist.md).")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
