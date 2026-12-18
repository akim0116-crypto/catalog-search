"""Manual RC promotion. Never emit subprocess output or candidate contents."""
import contextlib
import os
from pathlib import Path
import re
import subprocess
import sys
import unittest

import release_gate as gate
import validate_candidate as audit

REPO = "po-tamura/catalog-search"
REF = "refs/heads/catalog-release-candidate"
URL = f"https://github.com/{REPO}.git"
FILES = ("dev/catalogs.js", "live/catalogs.js", "scripts/retired_catalog_ids.json")
AUTH = ("-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential")


def require(condition):
    if not condition:
        raise RuntimeError("Promotion guard failed")


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, check=True,
                          text=True).stdout.strip()


def context():
    sha = os.environ["REVIEWED_SHA"]
    require(re.fullmatch("[0-9a-f]{40}", sha))
    expected = dict(GITHUB_ACTIONS="true", GITHUB_EVENT_NAME="workflow_dispatch",
                    GITHUB_REF=REF, GITHUB_REPOSITORY=REPO, GITHUB_SHA=sha,
                    GITHUB_WORKFLOW_REF=f"{REPO}/.github/workflows/catalog-dev-sync.yml@{REF}")
    require(all(os.getenv(k) == v for k, v in expected.items()))
    require(git("rev-parse", "HEAD") == sha)
    return sha


def remote(sha):
    require(git(*AUTH, "ls-remote", "--exit-code", "--refs", URL, REF) == f"{sha}\t{REF}")


def clean():
    require(not git("status", "--porcelain", "--untracked-files=all"))


def prepare():
    clean()
    with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink):
        result = audit.main(on_verified=lambda rows: gate.stage(Path.cwd(), rows))
    require(result == 0)
    gate.verify_site(Path.cwd())


def checked_tree(sha):
    gate.verify_site(Path.cwd())
    git("add", "--", *FILES)
    clean_paths = git("diff", "--cached", "--name-only", "--no-renames", sha).splitlines()
    require(set(FILES[:2]) <= set(clean_paths) <= set(FILES))
    require(not git("diff", "--name-only"))
    require(not git("ls-files", "--others", "--exclude-standard"))
    return git("write-tree")


def regressions():
    suite = unittest.defaultTestLoader.discover("scripts")
    expected = suite.countTestCases()
    require(expected >= 74)
    with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
        result = unittest.TextTestRunner(stream=sink).run(suite)
    require(result.wasSuccessful() and result.testsRun == expected and not result.skipped
            and not result.expectedFailures)
    print("Regression tests passed:", result.testsRun)


def test(sha, receipt):
    tree = checked_tree(sha)
    for command in ([sys.executable, "-B", "scripts/release_gate.py"],
                    [sys.executable, "-B", "scripts/promote_candidate.py", "regressions"],
                    ["node", "scripts/test_search_ui.cjs", "dev"],
                    ["node", "scripts/test_search_ui.cjs", "live"],
                    ["node", "scripts/test_browser.cjs"]):
        try:
            subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        except subprocess.CalledProcessError:
            print("Failed validation:", command[1:3] if command[0] == "node" else command[1:4])
            raise
    require(checked_tree(sha) == tree)
    with receipt.open("x") as f:
        f.write(tree)


def push(sha, receipt):
    tree = checked_tree(sha)
    require(tree == receipt.read_text())
    # Construct a single child without moving HEAD or updating another local ref.
    child = git("-c", "user.name=github-actions[bot]", "-c",
                "user.email=41898282+github-actions[bot]@users.noreply.github.com",
                "commit-tree", tree, "-p", sha, "-m", "Promote reviewed 595-document catalog")
    require(git("show", "-s", "--format=%P %T", child) == f"{sha} {tree}")
    require(context() == sha)
    remote(sha)
    # Compare-and-swap closes the race after ls-remote. The parent check above
    # makes the only permitted update a fast-forward from the reviewed SHA.
    git(*AUTH, "push", "--no-follow-tags", f"--force-with-lease={REF}:{sha}",
        URL, f"{child}:{REF}")
    remote(child)
    print("Verified candidate commit", child)


def main(step):
    sha = context()
    base = Path(os.environ["RUNNER_TEMP"])
    private = base / "catalog-promotion"
    receipt = base / "catalog-tested-tree"
    if step == "start":
        remote(sha)
        clean()
        git("clone", "--no-hardlinks", "--quiet", ".", str(private))
        return
    require(Path.cwd() == private.resolve())
    if step == "regressions":
        regressions()
    elif step == "prepare":
        prepare()
    elif step == "test":
        test(sha, receipt)
    elif step == "push":
        push(sha, receipt)
    else:
        raise ValueError("Unknown step")


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except Exception:
        raise SystemExit("Catalog promotion stopped. Check the failed step and remote revision.") from None
