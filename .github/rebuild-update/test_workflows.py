"""Run workflow shell steps against temporary repositories and stub RPM tools."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

workflows = Path(__file__).parents[1] / "workflows"


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "_tools").mkdir()
        for package in ("changed", "failed", "current"):
            pin = self.root / "rebuild" / package / "package.yaml"
            pin.parent.mkdir(parents=True)
            pin.write_text("original")

    def tool(self, name, script):
        path = self.root / "_tools" / name
        path.write_text("#!/bin/bash\n" + script)
        path.chmod(0o755)

    def step(self, workflow, job):
        config = yaml.safe_load((workflows / workflow).read_text())
        (script,) = (
            s["run"] for s in config["jobs"][job]["steps"] if s.get("shell") == "bash"
        )
        return subprocess.run(
            ["bash", "-eo", "pipefail", "-c", script],
            check=False,
            cwd=self.root,
            capture_output=True,
            text=True,
            env=dict(
                os.environ,
                HOME=str(self.root),
                TMPDIR=str(self.root),
                GITHUB_WORKSPACE=str(self.root),
                RUNNER_TEMP=str(self.root),
                BASE="HEAD^",
            ),
        )

    def test_partial_failure(self):
        self.tool(
            "rebuild-update",
            """
case "$2" in
  rebuild/failed/*) echo 'failed diff'; exit 1 ;;
  rebuild/changed/*) echo diff; echo new > "$2" ;;
esac
""",
        )
        result = self.step("rebuild-update.yml", "discover")
        self.assertEqual(result.returncode, 1)
        self.assertIn("failed diff", result.stdout)
        proposals = self.root / "proposals"
        self.assertEqual(list(proposals.iterdir()), [proposals / "changed"])
        self.assertEqual((proposals / "changed/package.yaml").read_text(), "new\n")

    def test_pr_selection(self):
        def git(*args):
            subprocess.run(
                [
                    "git",
                    "-c",
                    "user.name=Test",
                    "-c",
                    "user.email=test@example.org",
                    *args,
                ],
                cwd=self.root,
                check=True,
                env=dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull),
                capture_output=True,
            )

        self.tool("rebuild-build", 'echo "$1" >> builds')
        git("init")
        git("add", "rebuild", "_tools")
        git("commit", "-m", "base")
        (self.root / "rebuild/changed/package.yaml").write_text("new")
        git("commit", "-am", "pin")
        result = self.step("rebuild-check.yml", "build")
        self.assertEqual(result.returncode, 0, result.stderr)
        builds = self.root / "builds"
        self.assertEqual(builds.read_text(), "rebuild/changed/package.yaml\n")
        builds.write_text("")
        self.tool("rebuild-build", 'echo "$1" >> builds # shared change')
        git("commit", "-am", "tools")
        result = self.step("rebuild-check.yml", "build")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(builds.read_text().splitlines()), 3)
