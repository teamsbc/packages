> [!IMPORTANT]
> Issues for this repository are tracked at the [distribution bug tracker](https://github.com/teamsbc/distribution/issues).

# Packages

This repository contains the RPM packages used to build artifacts for [TeamSBC Linux](https://teamsbc.org/). The packages are built in GitHub Actions and uploaded to the repositories on any change to the `main` branch.

## Repositories

> [!NOTE]
> These repositories are only to be used during the production of TeamSBC [artifacts](https://github.com/teamsbc/artifacts) and are not configured on running systems.

Our CI publishes `common`, `firmware` and `rebuild` repositories on [packages.teamsbc.net](https://packages.teamsbc.net/index.html), each repository contains the packages in the related directory at the root of the repository. The `_tools` directory contains build scripts that are used (mostly) for the `rebuild` repository.

Repository URLs follow `https://packages.teamsbc.net/<branch>/<architecture>/<repository>/`,
for example `https://packages.teamsbc.net/main/aarch64/common/`. Each branch
tracks one Fedora major. When changing majors, rebuild without retaining old
packages before switching image builds to the new Fedora release.

### Common

The `common` repository contains packages that are used by all TeamSBC variants.

- `teamsbc-release`
- `teamsbc-config`
- `teamsbc-selinux`

### Firmware

The `firmware` repository contains firmware for various boards currently it contains the TeamSBC builds of u-boot which has subpackages per supported board.

- `teamsbc-uboot`

### Rebuild

The `rebuild` repository holds Fedora rebuilds for TeamSBC changes. These packages are often rebuilt because we want things to be packaged differently from upstream, more often than not to experiment with a change that is to be proposed in Fedora.

- `kernel`
- `selinux-policy`

## Package Signing

All RPMs are signed with the TeamSBC GPG key. The public key is published with the package repositories.

**Fingerprint:** `C171 94E3 2B91 4884 DEBB F250 C55F 3AC4 FD3F 8B75`

To manually import the key:

```
sudo rpm --import https://packages.teamsbc.net/RPM-GPG-KEY-teamsbc
```
