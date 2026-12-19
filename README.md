> [!IMPORTANT]
> Issues for this repository are tracked at the [distribution bug tracker](https://github.com/teamsbc/distribution/issues).

# Packages

This repository contains the RPM packages for the [TeamSBC Remix](https://teamsbc.org/). The packages are built in GitHub Actions and uploaded to the repositories on merge to `main`.

Manual runs rebuild all eligible packages. Select **Rebuild repositories without
retaining old packages** to replace repository metadata with the new builds only.
Cleanup removes unreferenced RPMs and metadata. The workflow refuses to replace
an existing repository with an empty one.

## Repositories

CI publishes `common`, `firmware` and `rebuild`. The `_tools` directory holds shared build scripts.
Each repository has a single URL per branch, Fedora version and architecture,
for example `https://packages.teamsbc.net/main/46/aarch64/common/`.

These repositories are used only during builds. CI uploads source and binary
RPMs directly into each repository root before updating `repomd.xml`. Replacing
an RPM under the same filename can cause a checksum mismatch for builds using
the previous metadata. If publication fails during that window, rerun it to
restore consistency. Refresh repository metadata before retrying affected builds.

### Common

The `common` repository contains packages that are used by all TeamSBC variants.

- `teamsbc-release`
- `teamsbc-config`
- `teamsbc-selinux`

### Firmware

The `firmware` repository contains firmware for various boards currently it contains the TeamSBC builds of u-boot which has subpackages per supported board.

- `teamsbc-uboot`.

### Rebuild

The `rebuild` repository holds Fedora rebuilds for TeamSBC changes.

- `selinux-policy`

## Package Signing

All RPMs are signed with the TeamSBC GPG key. The public key is published with the package repositories.

**Fingerprint:** `C171 94E3 2B91 4884 DEBB F250 C55F 3AC4 FD3F 8B75`

To manually import the key:

```
sudo rpm --import https://packages.teamsbc.net/RPM-GPG-KEY-teamsbc
```
