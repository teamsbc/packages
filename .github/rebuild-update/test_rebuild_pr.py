"""Exercise the pin publisher with local fixtures and mocked REST responses."""

import base64
import os
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import yaml

root = Path(__file__).parents[2]
publish = runpy.run_path(str(root / ".github/rebuild-update/rebuild_pr.py"))["publish"]
updater = publish.__globals__["updater"]


def blob(text):
    return {"content": base64.b64encode(text.encode()).decode(), "sha": "blob"}


class PullRequestTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name) / "selinux-policy"
        self.directory.mkdir()
        self.pin = root / "rebuild/selinux-policy/package.yaml"
        self.old = self.pin.read_text()
        self.new = self.bump("2.fc46")
        (self.directory / "package.yaml").write_text(self.new)
        (self.directory / "update.diff").write_text("diff <spec>")
        self.api = Mock()
        self.enterContext(patch.dict(publish.__globals__, api=self.api))
        self.enterContext(
            patch.dict(
                os.environ, GITHUB_REPOSITORY="teamsbc/packages", GITHUB_RUN_ID="1"
            )
        )
        self.main = {"object": {"sha": "main"}}
        self.refs = [
            {
                "ref": "refs/heads/rebuild-update/selinux-policy",
                "object": {"sha": "head"},
            }
        ]
        self.comparison = {
            "ahead_by": 1,
            "commits": [{"author": {"login": "github-actions[bot]"}}],
            "files": [{"filename": str(self.pin)}],
        }

    def bump(self, release):
        pin = yaml.safe_load(self.old)
        change = updater["candidate"](pin, (pin["epoch"] + 1, "1", release))
        return updater["render"](self.old, dict(change, sha256="a" * 64))

    def test_create(self):
        self.api.side_effect = [self.main, [], {}, blob(self.old), {}, [], {}]
        publish(self.pin, self.directory, "main")
        writes = [c for c in self.api.call_args_list if c.args[0] != "GET"]
        self.assertEqual([c.args[0] for c in writes], ["POST", "PUT", "POST"])
        self.assertEqual(writes[1].kwargs["content"], blob(self.new)["content"])
        self.assertEqual(writes[2].kwargs["base"], "main")
        self.assertIn("diff &lt;spec&gt;", writes[2].kwargs["body"])

    def test_refresh(self):
        self.api.side_effect = [
            self.main,
            self.refs,
            self.comparison,
            blob(self.bump("1.fc46")),
            {},
            [{"number": 7}],
            {},
        ]
        publish(self.pin, self.directory, "main")
        self.assertEqual(self.api.call_args.args, ("PATCH", "pulls/7"))

    def test_unchanged(self):
        self.api.side_effect = [
            self.main,
            self.refs,
            self.comparison,
            blob(self.new),
            [{"title": "rebuild: update selinux-policy to 1:1-2.fc46"}],
        ]
        publish(self.pin, self.directory, "main")
        self.assertTrue(all(c.args[0] == "GET" for c in self.api.call_args_list))

    def test_manual_commit(self):
        self.comparison["commits"][0]["author"] = None
        self.api.side_effect = [self.main, self.refs, self.comparison]
        with self.assertRaisesRegex(ValueError, "Manual changes"):
            publish(self.pin, self.directory, "main")

    def test_unrelated_edit(self):
        (self.directory / "package.yaml").write_text(self.new + "patches: []\n")
        with self.assertRaisesRegex(ValueError, "Unexpected pin"):
            publish(self.pin, self.directory, "main")
        self.api.assert_not_called()

    def test_older_candidate(self):
        self.api.side_effect = [
            self.main,
            self.refs,
            self.comparison,
            blob(self.bump("3.fc46")),
        ]
        with self.assertRaisesRegex(ValueError, "downgrade"):
            publish(self.pin, self.directory, "main")
