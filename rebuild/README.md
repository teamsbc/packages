# Fedora RPM rebuilds

## CI build

Each Fedora package has a directory containing a package.yaml pin.
Manual builds select all pins. Push builds select changed package directories,
and changes to _tools/rebuild-* select all packages in this repository.

Run the CI build from the repository root in a disposable Fedora 46 container
with rpm-build, python3-pyyaml, fedora-gpg-keys, curl and dnf5-plugins.
The command installs build dependencies in the container.

```bash
_tools/rebuild-build rebuild/selinux-policy/package.yaml /tmp/rebuild-rpms
```

The build uses rpmbuild -ra on the verified Fedora SRPM. It currently
applies no patches. Only newly built source and binary RPMs enter signing.
Each publication uses a separate build directory so a rebuild of the same
Fedora version leaves files referenced by live metadata intact until cleanup.
Keep this repository disabled on clients until package selection has been tested.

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

The comparison checks the binary package set, identities, dependency
expressions, paths, ownership, permissions, file digests, scriptlets and triggers. RPM
queries may report NOKEY if the host uses a different keyring from the
isolated verification above. Stop if verification itself fails. Matching
metadata does not establish byte-for-byte reproducibility or boot behavior.
