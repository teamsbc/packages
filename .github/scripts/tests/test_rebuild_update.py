"""Offline tests for Fedora source discovery, pin changes and failure handling."""

import io
import runpy
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import Mock, patch

import yaml

tools = Path(__file__).parents[3] / "_tools"
updater = runpy.run_path(str(tools / "rebuild-update"))
update = updater["update"]
candidate = updater["candidate"]
PIN = """name: example
epoch: 0
version: "1.9"
release: 9.fc46
revision: 5 # local revision
key: /usr/share/pki/rpm-gpg/RPM-GPG-KEY-fedora-46-primary
fingerprint: d924b10d3e810dabdd8b56b596e7e91491211fce
url: https://example.org/old.src.rpm
sha256: placeholder
patches:
  - file: patches/fix.patch
    reason: Fix the issue.
    upstream: local
    status: temporary
    remove_when: Fixed upstream.
"""


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.pin = yaml.safe_load(PIN)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.manifest = self.root / "package.yaml"
        self.manifest.write_text(PIN)
        self.cache = self.root / "cache"

    def test_release_only(self):
        new = candidate(self.pin, (0, "1.9", "10.fc46"))
        self.assertEqual(new["revision"], 1)
        self.assertEqual(
            new["url"],
            "https://kojipkgs.fedoraproject.org/packages/"
            "example/1.9/10.fc46/data/signed/91211fce/src/example-1.9-10.fc46.src.rpm",
        )
        self.assertEqual(self.pin["revision"], 5)

    def test_epoch_and_version_order(self):
        self.assertIsNotNone(candidate(self.pin, (1, "1", "1.fc46")))
        self.assertIsNotNone(candidate(self.pin, (0, "1.10", "1.fc46")))
        with self.assertRaisesRegex(ValueError, "downgrade"):
            candidate(self.pin, (0, "1.9~rc1", "11.fc46"))

    def test_preserve_comments_types_and_patch_metadata(self):
        new = candidate(self.pin, (0, "1.10", "1.fc46"))
        text = updater["render"](PIN, new)
        self.assertEqual(yaml.safe_load(text), new)
        self.assertIn("revision: 1 # local revision", text)
        self.assertEqual(text.split("patches:")[1], PIN.split("patches:")[1])

    @patch.object(subprocess, "check_output")
    def test_source_discovery(self, query):
        query.return_value = "example 0 1.10 1.fc46\n"
        self.assertEqual(
            updater["discover"]("example", 46, False), (0, "1.10", "1.fc46")
        )
        args = query.call_args.args[0]
        self.assertIn("--repo=fedora-source", args)
        self.assertIn("--releasever=46", args)
        self.assertIn("--refresh", args)
        for out in ("", "other 0 1.10 1.fc46", "example 0 1 1\nexample 0 2 2"):
            query.return_value = out
            with self.assertRaises(ValueError):
                updater["discover"]("example", 46, False)

    def test_wrong_major(self):
        with self.assertRaisesRegex(ValueError, "signing key"):
            update(self.manifest, 47, self.cache, write=True)

    def test_unchanged(self):
        propose = Mock()
        with patch.dict(
            update.__globals__,
            discover=Mock(return_value=(0, "1.9", "9.fc46")),
            propose=propose,
        ):
            update(self.manifest, 46, self.cache, write=True)
        propose.assert_not_called()
        self.assertEqual(self.manifest.read_text(), PIN)

    def test_write_only_after_validation(self):
        proposal = Mock(return_value="validated")
        with patch.dict(
            update.__globals__,
            discover=Mock(return_value=(0, "1.10", "1.fc46")),
            propose=proposal,
        ):
            update(self.manifest, 46, self.cache)
            self.assertEqual(self.manifest.read_text(), PIN)
            proposal.side_effect = subprocess.CalledProcessError(1, "rebuild-fetch")
            with self.assertRaises(subprocess.CalledProcessError):
                update(self.manifest, 46, self.cache, write=True)
            self.assertEqual(self.manifest.read_text(), PIN)
            proposal.side_effect = None
            update(self.manifest, 46, self.cache, write=True)
            self.assertEqual(self.manifest.read_text(), "validated")

    @patch.object(subprocess, "run")
    def test_failed_preparation(self, run):
        for log, message in (
            ("Reversed (or previously applied) patch detected!", "Possibly obsolete"),
            ("1 out of 2 hunks FAILED", "Patch conflict"),
            ("Missing source", "SRPM preparation failed"),
        ):
            run.return_value = subprocess.CompletedProcess([], 1, stdout=log)
            with (
                self.assertRaisesRegex(ValueError, message),
                redirect_stderr(io.StringIO()),
            ):
                updater["validate"](self.manifest, self.cache, self.root)
