"""Publish validated Fedora pin proposals without running package build scripts."""

import base64
import html
import json
import os
import re
import runpy
import sys
import urllib.request
from pathlib import Path
from urllib.parse import quote

import yaml

updater = runpy.run_path(str(Path(__file__).parents[2] / "_tools/rebuild-update"))


def api(method, path, **fields):
    request = urllib.request.Request(
        f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/{path}",
        method=method,
        headers={
            "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
            "Content-Type": "application/json",
        },
        data=json.dumps(fields).encode() if fields else None,
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def proposal(pin, directory):
    # Reconstruct the only permitted edit from the trusted main checkout.
    original = pin.read_text()
    old = yaml.safe_load(original)
    text = (directory / "package.yaml").read_text()
    new = yaml.safe_load(text)
    name = directory.name
    evr = new["epoch"], new["version"], new["release"]
    if (
        old["name"] != name
        or not re.fullmatch(r"[a-zA-Z0-9_+.-]+", name)
        or type(evr[0]) is not int
        or evr[0] < 0
        or not all(
            re.fullmatch(r"[a-zA-Z0-9_+~^.-]+", x) and x not in (".", "..")
            for x in evr[1:]
        )
        or not re.fullmatch(r"[0-9a-f]{64}", new["sha256"])
    ):
        raise ValueError("Invalid source identity or digest")
    expected = updater["candidate"](old, evr)
    if (
        not expected
        or updater["render"](original, dict(expected, sha256=new["sha256"])) != text
    ):
        raise ValueError("Unexpected pin changes")

    def label(package):
        return "{epoch}:{version}-{release}".format(**package)

    title = f"rebuild: update {name} to {label(new)}"
    diff = html.escape((directory / "update.diff").read_text())
    run = f"https://github.com/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
    if len(diff.encode()) > 55000:
        diff = (
            diff.encode()[:55000].decode(errors="ignore")
            + "\n… See the workflow artifact for the full diff."
        )
    body = (
        f"Update `{name}` from `{label(old)}` to `{label(new)}`.\n\n"
        f"[Signed Fedora SRPM]({new['url']}) · [Validation run]({run})\n\n"
        "Source verification and SRPM preparation passed with the existing downstream changes. "
        "Binary builds and boot tests are outside this check.\n\n"
        f"<details><summary>Pin and Fedora spec diff</summary>\n\n<pre>{diff}</pre>\n\n</details>"
    )
    return text.encode(), title, body


def publish(pin, directory, sha):
    content, title, body = proposal(pin, directory)
    branch = f"rebuild-update/{directory.name}"
    ref = quote(branch, safe="")
    owner = os.environ["GITHUB_REPOSITORY"].split("/")[0]
    if api("GET", "git/ref/heads/main")["object"]["sha"] != sha:
        raise ValueError("main advanced during discovery. Rerun the workflow.")
    refs = api("GET", f"git/matching-refs/heads/{branch}")
    head = next(
        (r["object"]["sha"] for r in refs if r["ref"] == f"refs/heads/{branch}"), None
    )
    if head is None:
        api("POST", "git/refs", ref=f"refs/heads/{branch}", sha=sha)
        head = sha
    if head != sha:
        comparison = api("GET", f"compare/{sha}...{head}")
        commits = comparison["commits"]
        if (
            len(commits) != comparison["ahead_by"]
            or any(
                (c["author"] or {}).get("login") != "github-actions[bot]"
                for c in commits
            )
            or any(f["filename"] != str(pin) for f in comparison["files"])
        ):
            raise ValueError(f"Manual changes on {branch}. Review before refreshing.")
    pulls = api("GET", f"pulls?state=open&base=main&head={owner}:{ref}")
    # A squash or rebase can leave the previous bot commits off main.
    # Start a new PR from main even when the stale tip already has this pin.
    if not pulls and head != sha:
        target = f"git/ref/heads/{branch}"
        if api("GET", target)["object"]["sha"] != head:
            raise ValueError(f"{branch} changed during validation. Rerun the workflow.")
        api("PATCH", f"git/refs/heads/{branch}", sha=sha, force=True)
        head = sha
    path = f"contents/{pin}"
    current = api("GET", f"{path}?ref={head}")
    previous = base64.b64decode(current["content"])
    if previous != content:
        prior = yaml.safe_load(previous)
        new = yaml.safe_load(content)
        updater["candidate"](prior, (new["epoch"], new["version"], new["release"]))
        api(
            "PUT",
            path,
            branch=branch,
            message=title,
            sha=current["sha"],
            content=base64.b64encode(content).decode(),
        )
    if not pulls:
        api("POST", "pulls", base="main", head=branch, title=title, body=body)
    elif previous != content or pulls[0]["title"] != title:
        api("PATCH", f"pulls/{pulls[0]['number']}", title=title, body=body)


if __name__ == "__main__":
    failed = False
    for directory in sorted(Path("proposals").iterdir()):
        try:
            publish(
                Path("rebuild") / directory.name / "package.yaml",
                directory,
                os.environ["GITHUB_SHA"],
            )
        except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError) as error:
            print(f"{directory.name}: {error}", file=sys.stderr)
            failed = True
    sys.exit(failed)
