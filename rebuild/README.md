# Fedora RPM rebuilds

## CI build

Each Fedora package has a directory containing a package.yaml pin.
Manual builds select all pins. Push builds select changed package directories,
and changes to _tools/rebuild-* select all packages in this repository.

Run the CI build from the repository root in a disposable Fedora 46 container
with rpm-build, python3-pyyaml, fedora-gpg-keys, curl, patch and dnf5-plugins.
The command installs build dependencies in the container.

```bash
_tools/rebuild-build rebuild/selinux-policy/package.yaml /tmp/rebuild-rpms
```

The build runs `_tools/rebuild-prepare`, installs build dependencies from the
resulting SRPM and runs `rpmbuild -ra`. Only newly built source and binary RPMs
enter signing. CI publishes both directly in the repository root. See the
[publication notes](../README.md#repositories) for how same-filename rebuilds
can temporarily affect checksum verification.

## Automatic update proposals

The Update Fedora rebuild pins workflow checks Fedora 46 daily at 05:27 UTC
and on manual dispatch from main. A read-only job runs the updater below.
Only successful changes reach the proposal artifact. A failed package leaves
diagnostics in the log and makes the run fail even if other proposals succeed.

A separate job uses the built-in GITHUB_TOKEN to create or refresh one PR
per package from `rebuild-update/<name>` to main. Enable **Allow GitHub Actions
to create and approve pull requests** in the repository's Actions settings
if permitted by organization policy. The workflow never approves or merges.
It stops on manual branch commits. Review those changes before resuming
automation. Closing a PR without updating the pin can result in a new PR on
the next run. Delete merged update branches to keep subsequent proposals clean.

Review the pin, Fedora spec diff and downstream patch diagnostics. Large diffs
are truncated in the PR and available in the run artifact for seven days.
Check the **Check Fedora rebuilds** workflow on the latest commit before
merging. GitHub may require a maintainer to approve workflow runs for
[PRs created with GITHUB_TOKEN](https://docs.github.com/en/actions/concepts/security/github_token).

PR checks build changed packages on x86_64 and aarch64. Changes to shared
rebuild tools run all rebuilds. The runners discard the RPMs. Only the
existing publication workflow signs and publishes fresh builds after merge.

Run the automation tests locally with
`python3 -m unittest discover -s .github/rebuild-update`. They use mocked
GitHub responses and disposable Git repositories.

## Check for a Fedora update

Run from the repository root in a disposable Fedora environment with the CI
dependencies above, DNF5, python3-rpm and the Fedora source repository configured.
Even a dry run can execute the spec's `%prep` when testing patches.

```bash
_tools/rebuild-update --fedora 46 rebuild/selinux-policy/package.yaml
```

The updater queries only `fedora-source` for the specified release. You can
also set `FEDORA_VERSION` instead of passing `--fedora`. This covers the current
Rawhide channel. Revisit source repository selection when tracking stable
Fedora updates. Use `--cached` to reuse DNF metadata. The old SRPM must be
available in the rebuild cache or from Fedora, and the candidate is downloaded
from Koji on every proposed update.

The command compares RPM epoch, version and release, including release-only
updates. A current pin exits successfully with empty stdout. For a newer build
it verifies both SRPMs against the pinned signing key, prints the pin and Fedora
spec diffs to stdout, then checks SRPM preparation with the local changes.
Review stderr and the exit status even if a diff was printed. Inspect possibly
obsolete patches upstream and rebase conflicts manually.

To repeat discovery and write the pin after successful validation, run

```bash
_tools/rebuild-update --fedora 46 --write rebuild/selinux-policy/package.yaml
git diff -- rebuild/selinux-policy/package.yaml
```

The new pin resets the TeamSBC revision to 1 and preserves local patch entries.
Review the final diff because Fedora may have changed between runs. Run the
CI build separately to test the binary RPMs. The updater publishes nothing.

## Prepare a standalone SRPM

Keep each Fedora source pin in its own package directory. See the
[kernel](kernel/package.yaml) and [SELinux policy](selinux-policy/package.yaml) pins.
The `release` is Fedora's complete release including the distribution tag.
Start `revision` at 1 for each new Fedora build and increment it for each
local change. For example, `1.fc46` becomes `1.fc46.teamsbc.1`. The SELinux
package currently changes only the release. Its policy comes from Fedora.

Run preparation in a disposable Fedora environment. RPM expands macros
and preparation can execute the spec's `%prep` script. Install any tools
needed by that script before preparation. Use `--offline` to require a
previously verified cached Fedora SRPM. This flag controls the fetcher only.

```bash
work=$(mktemp -d)
src=$(_tools/rebuild-prepare rebuild/selinux-policy/package.yaml "$work")
mock -r fedora-rawhide-x86_64 --uniqueext=teamsbc-rebuild \
    --resultdir="$work/result" --rebuild "$src"
```

### Adding changes

Each manifest may contain three ordered lists. Paths are relative to the
package directory. For example, a package with all three kinds of changes
could add these entries to its pin.

```yaml
spec_patches:
  - file: patches/install-defaults.patch
    reason: Install the TeamSBC defaults from %{SOURCE9000}.
    upstream: local
    status: permanent
    remove_when: Fedora ships equivalent defaults.
patches:
  - file: patches/fix-config-search.patch
    reason: Read vendor defaults from /usr.
    upstream: https://example.org/issues/123
    status: temporary
    remove_when: Fedora includes the fix.
sources:
  - file: sources/defaults.conf
    reason: Supply the vendor defaults.
    upstream: local
    status: permanent
    remove_when: Fedora ships equivalent defaults.
```

- Apply spec diffs to the original spec in order, without fuzz or offsets.
  Keep a single Release tag. The tool replaces its value after patching.
- Source patches become Patch9000, Patch9001 and so on. Use the standard
  RPM patch backend with `%autosetup` or `%autopatch`. The spec controls
  the strip level. Preparation checks for one application per patch in
  expanded `%prep` and runs `rpmbuild -bp` to catch conflicts.
- Extra files become Source9000, Source9001 and so on. Reference them in
  the spec using `%{SOURCE9000}` etc. Both lists are numbered independently.
  Keep basenames unique and avoid existing Fedora tags. Recheck references
  when reordering inputs.

Preparation checks the resulting SRPM identity and the presence of all
added source files and patches. Keep the patch rationale, upstream reference
and removal condition current when refreshing pins. Run the offline tests
with `python3 -m unittest discover -s .github/scripts/tests` on Fedora with
the Python RPM bindings and PyYAML installed.

## Rebuilding the Fedora SELinux policy baseline

Run from the packages repository root on x86_64 Fedora with Mock access,
a Fedora 46 Rawhide Mock configuration, Fedora 46 public key, curl,
Python 3.11 or newer, PyYAML and RPM 6. Check the release before building
because Rawhide advances.

```bash
set -e
work=$(mktemp -d)
echo "$work"
grep releasever /etc/mock/templates/fedora-rawhide.tpl
src=$(_tools/rebuild-fetch rebuild/selinux-policy/package.yaml)
_tools/rebuild-fetch --offline rebuild/selinux-policy/package.yaml
time mock -r fedora-rawhide-x86_64 --uniqueext=teamsbc-policy \
    --resultdir="$work/result" --rebuild "$src"
```

The fetcher checks the digest, signing key fingerprint, RPM signature and
source identity on every run. Only verified downloads enter the cache under
~/.cache/teamsbc/srpms/. Preserve that directory to replay old pins if Koji
removes an input. An offline fetch still verifies the file. Mock itself
needs repository access and uses a moving buildroot. Keep installed_pkgs.log
and state.log alongside the RPMs. Use a distinct Mock suffix for concurrent runs.

## Compare with Fedora

For the initial 45.34-1.fc46 pin, download all seven binary RPMs from Fedora's
signed Koji directory while available. Use a fresh reference directory.

```bash
mkdir "$work/fedora"
url=https://kojipkgs.fedoraproject.org/packages/selinux-policy/45.34/1.fc46/data/signed/91211fce/noarch
for suffix in '' -devel -doc -minimum -mls -sandbox -targeted; do
    file="selinux-policy$suffix-45.34-1.fc46.noarch.rpm"
    curl -fsSL "$url/$file" -o "$work/fedora/$file"
done
rpmkeys --dbpath="$work/keys" --import /usr/share/pki/rpm-gpg/RPM-GPG-KEY-fedora-46-primary
rpmkeys --dbpath="$work/keys" -Kv "$work"/fedora/*.rpm
_tools/rebuild-compare "$work/fedora" "$work/result"
```

When comparing a release-only rebuild to Fedora, pass the TeamSBC revision
as a third argument, for example `_tools/rebuild-compare "$work/fedora" "$work/result" 1`.
This requires the matching release suffix on every RPM filename and
normalizes the suffix in package identities and dependencies.

The comparison checks the binary package set, identities, dependency
expressions, paths, ownership, permissions, file digests, scriptlets and triggers. RPM
queries may report NOKEY if the host uses a different keyring from the
isolated verification above. Stop if verification itself fails. Matching
metadata does not establish byte-for-byte reproducibility or boot behavior.
