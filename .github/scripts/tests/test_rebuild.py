"""Exercise SRPM preparation offline with a synthetic source package."""

import difflib
import itertools
import runpy
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import rpm

prepare = runpy.run_path(str(Path(__file__).parents[3] / "_tools/rebuild-prepare"))[
    "prepare"
]
KEY = Path("/usr/share/pki/rpm-gpg/RPM-GPG-KEY-fedora-46-primary")
SPEC = """Name: example
Version: 1
Epoch: 2
Release: 1.fc46
Summary: Test
License: MIT
Source0: original.txt

%description
Test

%prep
%setup -q -c -T
cp %{SOURCE0} message
%autopatch -p1

%build
echo done
"""


@unittest.skipUnless(
    KEY.exists() and shutil.which("rpmbuild"), "Fedora RPM tools required"
)
class RebuildTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "SOURCES").mkdir()
        (self.root / "SOURCES/original.txt").write_text("original\n")
        spec = self.root / "example.spec"
        spec.write_text(SPEC)
        subprocess.run(
            ["rpmbuild", "--define", f"_topdir {self.root}", "-bs", spec],
            check=True,
            capture_output=True,
        )
        (self.src,) = (self.root / "SRPMS").glob("*.src.rpm")
        self.pin = {
            "name": "example",
            "epoch": 2,
            "version": "1",
            "release": "1.fc46",
            "revision": 1,
            "key": str(KEY),
        }

    def add(self, group, name, text):
        (self.root / name).write_text(text)
        self.pin.setdefault(group, []).append(
            {
                "file": name,
                "reason": "test",
                "status": "temporary",
                "upstream": "local",
                "remove_when": "test ends",
            }
        )

    def build(self):
        top = self.root / "work"
        top.mkdir()
        return prepare(self.root / "package.yaml", self.pin, self.src, top)

    def test_patches_and_sources(self):
        modified = SPEC.replace("echo done", "cat %{SOURCE9000}")
        self.add(
            "spec_patches",
            "example.patch",
            "".join(
                difflib.unified_diff(
                    SPEC.splitlines(True),
                    modified.splitlines(True),
                    "example.spec",
                    "example.spec",
                )
            ),
        )
        self.add(
            "patches",
            "first.patch",
            "--- a/message\n+++ b/message\n@@ -1 +1 @@\n-original\n+one\n",
        )
        self.add(
            "patches",
            "second.patch",
            "--- a/message\n+++ b/message\n@@ -1 +1 @@\n-one\n+two\n",
        )
        self.add("sources", "extra.txt", "extra\n")
        output = self.build()
        self.assertEqual(output.name, "example-1-1.fc46.teamsbc.1.src.rpm")
        (message,) = (self.root / "work/BUILD").rglob("message")
        self.assertEqual(message.read_text(), "two\n")

    def test_release_order(self):
        result = self.build()
        release = subprocess.check_output(
            ["rpm", "-qp", "--qf", "%{RELEASE}", result], text=True
        )
        releases = ["1.fc46", release, "1.fc46.teamsbc.2", "2.fc46"]
        for a, b in itertools.pairwise(releases):
            self.assertLess(rpm.labelCompare(("2", "1", a), ("2", "1", b)), 0)

    def test_collision(self):
        self.add("sources", "original.txt", "duplicate")
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.build()

    def test_patch_not_applied(self):
        self.add(
            "spec_patches",
            "disable.patch",
            "".join(
                difflib.unified_diff(
                    SPEC.splitlines(True),
                    SPEC.replace("%autopatch -p1", "").splitlines(True),
                    "example.spec",
                    "example.spec",
                )
            ),
        )
        self.add("patches", "missing.patch", "unapplied")
        with self.assertRaisesRegex(ValueError, "Expected one application"):
            self.build()

    def test_unused_source(self):
        self.add("sources", "extra.txt", "unused")
        with self.assertRaisesRegex(ValueError, "Unused extra source"):
            self.build()

    def test_patch_conflict(self):
        self.add(
            "patches",
            "conflict.patch",
            "--- a/message\n+++ b/message\n@@ -1 +1 @@\n-missing\n+new\n",
        )
        with self.assertRaises(subprocess.CalledProcessError):
            self.build()

    def test_spec_offset(self):
        self.add(
            "spec_patches",
            "stale.patch",
            "--- a/example.spec\n+++ b/example.spec\n@@ -2 +2 @@\n-Name: example\n+Name: renamed\n",
        )
        with self.assertRaisesRegex(ValueError, "offset"):
            self.build()

    def test_invalid_revision(self):
        self.pin["revision"] = True
        with self.assertRaisesRegex(ValueError, "positive integer"):
            self.build()
