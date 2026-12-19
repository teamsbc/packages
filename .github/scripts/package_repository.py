#!/usr/bin/env python3
"""Select package sources and update rpm-md repositories without fetching RPMs."""

import argparse
import bz2
import gzip
import lzma
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET


REPOMD_NS = "http://linux.duke.edu/metadata/repo"
PRIMARY_NS = "http://linux.duke.edu/metadata/common"


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args]).decode()


def select_packages(root, repository, metadata, force=False):
    pattern = "*/package.yaml" if repository == "rebuild" else "*/*.spec"
    packages = sorted({str(entry.parent.relative_to(root))
                       for entry in (root / repository).glob(pattern)})
    baseline = None
    if metadata.is_file():
        baseline = ET.parse(metadata).findtext(f"{{{REPOMD_NS}}}revision")
    head = git(root, "rev-parse", "HEAD").strip()
    print(f"Repository: {repository}; published revision: {baseline!r}; HEAD: {head}",
          file=sys.stderr)
    if not baseline or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", baseline):
        print("Published revision is missing or invalid; rebuilding all packages.", file=sys.stderr)
        return packages

    if subprocess.run(
        ["git", "-C", str(root), "cat-file", "-e", f"{baseline}^{{commit}}"],
        check=False, stderr=subprocess.DEVNULL,
    ).returncode != 0:
        print("Published revision is not available locally; rebuilding all packages.", file=sys.stderr)
        return packages

    if baseline != head and subprocess.run(
        ["git", "-C", str(root), "merge-base", "--is-ancestor", head, baseline],
        check=False,
    ).returncode == 0:
        print("A newer commit is already published; skipping this older run.", file=sys.stderr)
        return []
    if force:
        print("Manual rebuild requested; rebuilding all packages.", file=sys.stderr)
        return packages
    if subprocess.run(
        ["git", "-C", str(root), "merge-base", "--is-ancestor", baseline, head],
        check=False,
    ).returncode != 0:
        print("Published revision is not an ancestor of HEAD; rebuilding all packages.",
              file=sys.stderr)
        return packages

    changed = git(root, "diff", "--name-only", "--no-renames", "-z", baseline, head).split("\0")
    shared = [path for path in changed
              if path == ".github/workflows/build.yml" or path.startswith(".github/scripts/")
              or (repository == "rebuild" and path.startswith("_tools/rebuild-"))
              or path.startswith(f"{repository}/") and len(path.split("/")) == 2]
    if shared:
        print(f"Shared build inputs changed; rebuilding all packages: {', '.join(shared)}",
              file=sys.stderr)
        return packages
    selected = [package for package in packages
                if any(path.startswith(f"{package}/") for path in changed)]
    for package in selected:
        paths = [path for path in changed if path.startswith(f"{package}/")]
        print(f"{package}: changed files: {', '.join(paths)}", file=sys.stderr)
    if not selected:
        print("No package inputs changed; nothing to rebuild.", file=sys.stderr)
    return selected


def fetch_metadata(uri, directory, *, primary_only=False):
    """Fetch the manifest and either primary or all referenced metadata."""
    location = urlsplit(uri)
    if location.scheme != "s3" or not location.netloc:
        raise ValueError("Expected an s3:// repository URL")
    key = f"{location.path.strip('/')}/repodata/repomd.xml"
    keys = json.loads(subprocess.check_output([
        "aws", "s3api", "list-objects-v2", "--bucket", location.netloc,
        "--prefix", key, "--query", "Contents[].Key", "--output", "json",
    ])) or []
    if key not in keys:
        return

    def download(href):
        path = relative_path(href)
        target = directory / path
        target.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["aws", "s3", "cp", f"{uri.rstrip('/')}/{href}",
                        str(target), "--no-progress"], check=True)

    download("repodata/repomd.xml")
    data = f"{{{REPOMD_NS}}}data"
    if primary_only:
        data += "[@type='primary']"
    for item in ET.parse(directory / "repodata/repomd.xml").findall(
        f"{data}/{{{REPOMD_NS}}}location"
    ):
        download(item.attrib["href"])


def relative_path(href):
    path = PurePosixPath(href)
    if (not href or path.is_absolute() or ".." in path.parts
            or urlsplit(href).scheme or urlsplit(href).netloc
            or urlsplit(href).query or urlsplit(href).fragment):
        raise ValueError(f"Repository path must be relative: {href}")
    return str(path)


def cleanup_repository(uri, directory):
    """Remove old, unreferenced RPMs and metadata after validating the manifest."""
    fetch_metadata(uri, directory, primary_only=True)
    manifest = directory / "repodata/repomd.xml"
    if not manifest.is_file():
        print(f"No published repository at {uri}; skipping cleanup.")
        return
    root = ET.parse(manifest).getroot()
    if root.tag != f"{{{REPOMD_NS}}}repomd":
        raise ValueError("Invalid repository manifest")
    referenced = {"repodata/repomd.xml"}
    primary = []
    for data in root.findall(f"{{{REPOMD_NS}}}data"):
        location = data.find(f"{{{REPOMD_NS}}}location")
        if location is None or "href" not in location.attrib:
            raise ValueError("Metadata entry has no location")
        href = relative_path(location.attrib["href"])
        referenced.add(href)
        if data.get("type") == "primary":
            primary.append(href)
    if len(primary) != 1:
        raise ValueError("Expected exactly one primary metadata file")
    primary_path = directory / primary[0]
    opener = {".gz": gzip.open, ".bz2": bz2.open, ".xz": lzma.open}.get(
        primary_path.suffix, open)
    if primary_path.suffix == ".zst":
        tree = ET.ElementTree(ET.fromstring(subprocess.check_output(
            ["zstd", "--decompress", "--stdout", str(primary_path)])))
    else:
        with opener(primary_path, "rb") as stream:
            tree = ET.parse(stream)
    if tree.getroot().tag != f"{{{PRIMARY_NS}}}metadata":
        raise ValueError("Invalid primary metadata")
    packages = tree.getroot().findall(f"{{{PRIMARY_NS}}}package")
    if int(tree.getroot().attrib["packages"]) != len(packages):
        raise ValueError("Primary package count does not match its contents")
    for package in packages:
        location = package.find(f"{{{PRIMARY_NS}}}location")
        if location is None or "href" not in location.attrib or location.get("base"):
            raise ValueError("Package has no local location")
        referenced.add(relative_path(location.attrib["href"]))

    location = urlsplit(uri)
    prefix = location.path.strip("/") + "/" if location.path.strip("/") else ""
    objects = json.loads(subprocess.check_output([
        "aws", "s3api", "list-objects-v2", "--bucket", location.netloc,
        "--prefix", prefix, "--output", "json",
    ])).get("Contents", [])
    keys = {obj["Key"] for obj in objects}
    missing = {prefix + path for path in referenced} - keys
    if missing:
        raise ValueError(f"Referenced objects are missing: {sorted(missing)}")
    stale = []
    for obj in objects:
        key = obj["Key"]
        relative = key[len(prefix):]
        if (relative not in referenced
                and (relative.endswith(".rpm") or relative.startswith("repodata/"))):
            stale.append({"Key": key})
    for start in range(0, len(stale), 1000):
        batch = stale[start:start + 1000]
        response = subprocess.check_output([
            "aws", "s3api", "delete-objects", "--bucket", location.netloc,
            "--delete", json.dumps({"Objects": batch, "Quiet": True}), "--output", "json",
        ])
        # AWS CLI may print nothing for a successful quiet delete response.
        result = json.loads(response) if response.strip() else {}
        if result.get("Errors"):
            raise RuntimeError(f"Failed to delete repository objects: {result['Errors']}")
    print(f"Removed {len(stale)} unreferenced objects from {uri}.")


def cleanup_tree(uri):
    """Clean every version/architecture/repository under a published tree."""
    location = urlsplit(uri)
    if location.scheme != "s3" or not location.netloc:
        raise ValueError("Expected an s3:// repository URL")
    prefix = location.path.strip("/") + "/" if location.path.strip("/") else ""
    objects = json.loads(subprocess.check_output([
        "aws", "s3api", "list-objects-v2", "--bucket", location.netloc,
        "--prefix", prefix, "--output", "json",
    ])).get("Contents", [])
    suffix = "/repodata/repomd.xml"
    for obj in objects:
        relative = obj["Key"][len(prefix):]
        if relative.endswith(suffix) and len(relative[:-len(suffix)].split("/")) == 3:
            repo_uri = f"{uri.rstrip('/')}/{relative[:-len(suffix)]}"
            with tempfile.TemporaryDirectory() as temp:
                cleanup_repository(repo_uri, Path(temp))


def merge_metadata(new, old, output, revision, from_scratch=False):
    subprocess.run(["createrepo_c", "--revision", revision, str(new)], check=True)
    if not from_scratch and (old / "repodata/repomd.xml").is_file():
        subprocess.run([
            "mergerepo_c", "--repo", str(new), "--repo", str(old),
            "--method", "repo", "--omit-baseurl", "--no-database",
            "--outputdir", str(output),
        ], check=True)
    else:
        shutil.copytree(new / "repodata", output / "repodata")

    # mergerepo_c generates a timestamp revision. Record the published source
    # commit in the same object that makes the merged metadata visible to DNF.
    manifest = output / "repodata/repomd.xml"
    tree = ET.parse(manifest)
    revision_element = tree.find(f"{{{REPOMD_NS}}}revision")
    if revision_element is None:
        revision_element = ET.SubElement(tree.getroot(), f"{{{REPOMD_NS}}}revision")
    revision_element.text = revision
    ET.register_namespace("", REPOMD_NS)
    ET.register_namespace("rpm", "http://linux.duke.edu/metadata/rpm")
    tree.write(manifest, encoding="utf-8", xml_declaration=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser("fetch")
    fetch.add_argument("uri")
    fetch.add_argument("directory", type=Path)
    select = commands.add_parser("select")
    select.add_argument("repository", choices=["common", "firmware", "rebuild"])
    select.add_argument("metadata", type=Path)
    select.add_argument("--force", action="store_true")
    tree = commands.add_parser("cleanup-tree")
    tree.add_argument("uri")
    cleanup = commands.add_parser("cleanup")
    cleanup.add_argument("uri")
    cleanup.add_argument("directory", type=Path)
    merge = commands.add_parser("merge")
    merge.add_argument("new", type=Path)
    merge.add_argument("old", type=Path)
    merge.add_argument("output", type=Path)
    merge.add_argument("revision")
    merge.add_argument("--from-scratch", action="store_true")
    args = parser.parse_args()
    if args.command == "fetch":
        fetch_metadata(args.uri, args.directory)
    elif args.command == "cleanup-tree":
        cleanup_tree(args.uri)
    elif args.command == "cleanup":
        cleanup_repository(args.uri, args.directory)
    elif args.command == "select":
        for package in select_packages(Path.cwd(), args.repository, args.metadata, args.force):
            print(package)
    else:
        merge_metadata(args.new, args.old, args.output, args.revision, args.from_scratch)


if __name__ == "__main__":
    main()
