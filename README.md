> [!IMPORTANT]
> Issues for this repository are tracked at the [distribution bug tracker](https://github.com/teamsbc/distribution/issues).

# Packages

This repository contains the RPM packages for the [TeamSBC Remix](https://teamsbc.org/). The packages are built in GitHub Actions and uploaded to the repositories on merge to `main`.

Manual runs rebuild all eligible packages. To remove packages no longer built
from the latest repositories, select **Rebuild repositories without retaining
old packages** when starting a manual run. This creates metadata from the new
builds only; cleanup removes RPMs no longer referenced by that metadata. Earlier
dated snapshots retain their existing contents until normal snapshot retention
removes them; a snapshot for the current day may be refreshed. An existing
repository with no eligible packages is not emptied by this option: the run
fails instead.

## Repositories

CI publishes `common`, `firmware` and `rebuild`. The `_tools` directory holds shared build scripts.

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
