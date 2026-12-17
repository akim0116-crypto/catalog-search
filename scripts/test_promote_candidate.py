import contextlib
import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import promote_candidate as p


class PromotionTests(unittest.TestCase):
    """Only synthetic files and a local, throwaway Git remote are used."""

    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        base = Path(tmp)
        self.remote = base / "remote.git"
        self.receipt = base / "catalog-tested-tree"
        self.enterContext(patch.object(p, "URL", str(self.remote)))
        self.enterContext(contextlib.chdir(base))
        p.git("init", "--bare", "-q", str(self.remote))
        p.git("init", "-q", "-b", p.audit.RC, "source")
        os.chdir("source")
        for path in p.FILES[:2]:
            Path(path).parent.mkdir()
            Path(path).write_text("baseline")
        p.git("add", ".")
        p.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
              "commit", "-qm", "baseline")
        self.sha = p.git("rev-parse", "HEAD")
        p.git("push", str(self.remote), "HEAD:" + p.REF)
        p.git("checkout", "--detach", self.sha)
        settings = dict(GITHUB_ACTIONS="true", GITHUB_EVENT_NAME="workflow_dispatch",
                        GITHUB_REF=p.REF, GITHUB_REPOSITORY=p.REPO,
                        GITHUB_SHA=self.sha, REVIEWED_SHA=self.sha, RUNNER_TEMP=tmp,
                        GITHUB_WORKFLOW_REF=f"{p.REPO}/.github/workflows/catalog-dev-sync.yml@{p.REF}")
        # Don't snapshot the runner environment, which can include credentials.
        self.enterContext(patch.object(os, "environ", settings))
        self.enterContext(patch.object(os, "getenv", settings.get))
        self.settings = settings
        p.main("start")
        os.chdir(base / "catalog-promotion")
        self.enterContext(patch.object(p.gate, "verify_site"))

    def change(self):
        Path("scripts").mkdir()
        for path in p.FILES:
            Path(path).write_text("synthetic")

    def approve_tree(self):
        self.change()
        self.receipt.write_text(p.checked_tree(self.sha))

    def test_only_single_child_and_three_paths(self):
        self.approve_tree()
        with contextlib.redirect_stdout(io.StringIO()):
            p.main("push")
        p.git("fetch", str(self.remote), p.REF)
        self.assertEqual(p.git("rev-parse", "FETCH_HEAD^"), self.sha)
        self.assertEqual(set(p.git("diff", "--name-only", self.sha, "FETCH_HEAD").splitlines()),
                         set(p.FILES))

    def test_wrong_event_branch_or_sha(self):
        for k, v in (("GITHUB_REF", "refs/heads/main"), ("GITHUB_EVENT_NAME", "schedule"),
                     ("GITHUB_EVENT_NAME", "push"), ("REVIEWED_SHA", "a"*40),
                     ("GITHUB_REPOSITORY", "other/repo"), ("GITHUB_WORKFLOW_REF", "other")):
            before = self.settings[k]
            self.settings[k] = v
            with self.subTest(k=k), self.assertRaises(RuntimeError):
                p.context()
            self.settings[k] = before

    def test_reject_unreviewed_extra_file(self):
        self.change()
        Path("extra").touch()
        with self.assertRaises(RuntimeError):
            p.checked_tree(self.sha)
        p.git("add", "extra")
        with self.assertRaises(RuntimeError):
            p.checked_tree(self.sha)

    def test_reject_post_test_mutation(self):
        self.approve_tree()
        Path(p.FILES[0]).write_text("different")
        with self.assertRaises(RuntimeError):
            p.main("push")
        p.remote(self.sha)

    def test_failed_suite_cannot_push(self):
        self.change()
        run = subprocess.run
        def fail_test(command, **kwargs):
            if command[0] != "git":
                raise subprocess.CalledProcessError(1, "synthetic test")
            return run(command, **kwargs)
        with patch.object(subprocess, "run", side_effect=fail_test), self.assertRaises(subprocess.CalledProcessError):
            p.main("test")
        self.assertFalse(self.receipt.exists())
        with self.assertRaises(FileNotFoundError):
            p.main("push")
        p.remote(self.sha)

    def test_remote_race_after_last_check(self):
        self.approve_tree()
        other = p.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                      "commit-tree", "HEAD^{tree}", "-p", self.sha, "-m", "concurrent")
        check = p.remote
        def race(sha):
            check(sha)
            p.git("push", str(self.remote), other + ":" + p.REF)
        with patch.object(p, "remote", side_effect=race), self.assertRaises(subprocess.CalledProcessError):
            p.main("push")
        p.remote(other)
        with self.assertRaises(RuntimeError):
            p.main("push")

    def test_audit_failure_stops(self):
        with patch.object(p.audit, "main", return_value=1), self.assertRaises(RuntimeError):
            p.main("prepare")
        p.remote(self.sha)
