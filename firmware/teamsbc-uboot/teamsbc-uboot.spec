%global candidate rc4
%global uboot_version %{version}%{?candidate:-%{candidate}}
# No ELF binaries, only firmware blobs; disable empty debuginfo/debugsource packages
%global debug_package %{nil}

Name:     teamsbc-uboot
Version:  2027.01
Release:  0.2%{?candidate:.%{candidate}}%{?dist}
Summary:  U-Boot firmware images for TeamSBC
License:  GPL-2.0-or-later AND LicenseRef-Callaway-BSD AND LGPL-2.1-or-later AND LGPL-2.0-or-later
URL:      https://u-boot-project.org/
ExclusiveArch: aarch64

Source0:  https://git.u-boot-project.org/u-boot/u-boot/-/archive/v%{uboot_version}/u-boot-v%{uboot_version}.tar.bz2
# TPM configuration shared by both Raspberry Pi builds.
Source1:  rpi-tpm-measured-boot.config
# LetsTrust overlay shipped only for Raspberry Pi 4.
Source2:  rpi4-letstrust.dts
# https://github.com/rockchip-linux/rkbin/blob/master/bin/rk35/rk3566_ddr_1056MHz_v1.25.bin
Source3:  rk3566_ddr_1056MHz_v1.25.bin

# Shared Fedora patches (0-99), applied to every board.
Patch0:   enable-bootmenu-by-default.patch
Patch2:   efi-enable-set-variable-rt-with-volatile-storage.patch
# Build with OpenSSL configurations that do not provide engines (including 4.x).
Patch3:   fix-build-on-engine-less-OpenSSL-versions-configurations.patch

# Raspberry Pi 5 patches (100-199), applied only to its source tree.
Patch101: rpi5-2gb-rev-1.0-quirk.patch

BuildRequires: arm-trusted-firmware-armv8
BuildRequires: bc
BuildRequires: bison
BuildRequires: dtc
BuildRequires: flex
BuildRequires: gcc
BuildRequires: gnutls-devel
BuildRequires: libuuid-devel
BuildRequires: make
BuildRequires: ncurses-devel
BuildRequires: openssl-devel
BuildRequires: perl-interpreter
BuildRequires: python3-devel
BuildRequires: python3-libfdt
BuildRequires: python3-pyelftools
BuildRequires: python3-setuptools
BuildRequires: SDL2-devel
BuildRequires: swig
BuildRequires: xxd

%description
U-Boot firmware images for TeamSBC supported boards.

%package rpi4
Summary:  U-Boot firmware for Raspberry Pi 4
BuildArch: noarch

%description rpi4
U-Boot firmware image for Raspberry Pi 4.

%package rpi4-letstrust
Summary:  LetsTrust TPM overlay for Raspberry Pi 4
BuildArch: noarch
Requires: %{name}-rpi4 = %{version}-%{release}

%description rpi4-letstrust
Device tree overlay for the LetsTrust TPM module (Infineon SLB9672) on
Raspberry Pi 4. Enables the TPM via SPI GPIO bitbanging for use with
U-Boot measured boot (EFI TCG2) and Linux.

%package rpi5
Summary:  U-Boot firmware for Raspberry Pi 5
BuildArch: noarch

%description rpi5
U-Boot firmware image for Raspberry Pi 5.

%package radxa-zero-3
Summary:  U-Boot firmware for Radxa Zero 3
BuildArch: noarch

%description radxa-zero-3
U-Boot firmware image for Radxa Zero 3 (rk3566).

%package radxa-rock-pi-e
Summary:  U-Boot firmware for Radxa ROCK Pi E (DDR3)
BuildArch: noarch

%description radxa-rock-pi-e
U-Boot firmware image for Radxa ROCK Pi E (rk3328) with DDR3 memory.

%package radxa-rock-pi-e-v3
Summary:  U-Boot firmware for Radxa ROCK Pi E V3 (DDR4)
BuildArch: noarch

%description radxa-rock-pi-e-v3
U-Boot firmware image for Radxa ROCK Pi E V3 (rk3328) with DDR4 memory.

%prep
%setup -q -c -n %{name}-%{uboot_version}
mv u-boot-v%{uboot_version} u-boot
(
  cd u-boot
  %autopatch -p1 -M 99
)

# Derive the RPi 5 tree from the shared tree before applying its extra patches.
cp -a u-boot u-boot-rpi5
(
  cd u-boot-rpi5
  %autopatch -p1 -m 100 -M 199
)

%build
# Raspberry Pi 4 and 5 share a defconfig and TPM fragment, but not a patch set.
for board in rpi4 rpi5; do
  srcdir=u-boot
  if [ "$board" = rpi5 ]; then
    srcdir=u-boot-rpi5
  fi
  builddir="$PWD/builds/$board"
  mkdir -p "$builddir"
  make -C "$srcdir" rpi_arm64_defconfig O="$builddir"
  "$srcdir/scripts/kconfig/merge_config.sh" -m -O "$builddir" \
    "$builddir/.config" %{SOURCE1}
  make -C "$srcdir" olddefconfig O="$builddir"
  %make_build -C "$srcdir" HOSTCC="gcc $RPM_OPT_FLAGS" CROSS_COMPILE="" O="$builddir"
done

# Raspberry Pi 4 LetsTrust TPM overlay.
dtc -@ -I dts -O dtb -o builds/rpi4/letstrust-tpm-spi-gpio.dtbo %{SOURCE2}

# Radxa Zero 3 (rk3566), using the shared source tree.
mkdir -p builds/radxa-zero-3
make -C u-boot radxa-zero-3-rk3566_defconfig O="$PWD/builds/radxa-zero-3"
BL31=/usr/share/arm-trusted-firmware/rk3568/bl31.elf \
ROCKCHIP_TPL=%{SOURCE3} \
%make_build -C u-boot HOSTCC="gcc $RPM_OPT_FLAGS" CROSS_COMPILE="" O="$PWD/builds/radxa-zero-3"

# ROCK Pi E uses U-Boot TPL with DDR3 timings, V3 uses DDR4.
for board in rock-pi-e rock-pi-e-v3; do
  builddir="$PWD/builds/radxa-$board"
  mkdir -p "$builddir"
  make -C u-boot "${board}-rk3328_defconfig" O="$builddir"
  BL31=/usr/share/arm-trusted-firmware/rk3328/bl31.elf \
  %make_build -C u-boot HOSTCC="gcc $RPM_OPT_FLAGS" CROSS_COMPILE="" O="$builddir"
done

%install
install -pDm 0644 builds/rpi4/u-boot.bin \
  %{buildroot}%{_datadir}/%{name}/rpi4/u-boot.bin
install -pDm 0644 builds/rpi5/u-boot.bin \
  %{buildroot}%{_datadir}/%{name}/rpi5/u-boot.bin
install -pDm 0644 builds/rpi4/letstrust-tpm-spi-gpio.dtbo \
  %{buildroot}%{_datadir}/%{name}/rpi4/letstrust-tpm-spi-gpio.dtbo

for board in radxa-zero-3 radxa-rock-pi-e radxa-rock-pi-e-v3; do
  install -pDm 0644 "builds/$board/u-boot-rockchip.bin" \
    "%{buildroot}%{_datadir}/%{name}/$board/u-boot-rockchip.bin"
done

%files rpi4
%license u-boot/Licenses/gpl-2.0.txt
%dir %{_datadir}/%{name}/
%dir %{_datadir}/%{name}/rpi4/
%{_datadir}/%{name}/rpi4/u-boot.bin

%files rpi4-letstrust
%license u-boot/Licenses/gpl-2.0.txt
%{_datadir}/%{name}/rpi4/letstrust-tpm-spi-gpio.dtbo

%files rpi5
%license u-boot/Licenses/gpl-2.0.txt
%dir %{_datadir}/%{name}/
%dir %{_datadir}/%{name}/rpi5/
%{_datadir}/%{name}/rpi5/u-boot.bin

%files radxa-zero-3
%license u-boot/Licenses/gpl-2.0.txt
%dir %{_datadir}/%{name}/
%dir %{_datadir}/%{name}/radxa-zero-3/
%{_datadir}/%{name}/radxa-zero-3/u-boot-rockchip.bin

%files radxa-rock-pi-e
%license u-boot/Licenses/gpl-2.0.txt
%dir %{_datadir}/%{name}/
%dir %{_datadir}/%{name}/radxa-rock-pi-e/
%{_datadir}/%{name}/radxa-rock-pi-e/u-boot-rockchip.bin

%files radxa-rock-pi-e-v3
%license u-boot/Licenses/gpl-2.0.txt
%dir %{_datadir}/%{name}/
%dir %{_datadir}/%{name}/radxa-rock-pi-e-v3/
%{_datadir}/%{name}/radxa-rock-pi-e-v3/u-boot-rockchip.bin

%changelog
* Mon Dec 28 2026 Simon de Vlieger <cmdr@supakeen.com> - 2027.01-0.2.rc4
- Add separate Radxa ROCK Pi E (DDR3) and ROCK Pi E V3 (DDR4) images.

* Wed Dec 09 2026 Simon de Vlieger <cmdr@supakeen.com> - 2027.01-0.1.rc4
- Update to U-Boot 2027.01 RC4.
- Drop obsolete VBE, RPi NVMe, and boot partition patches now covered upstream.
- Import Fedora's engine-less OpenSSL fixes and build with openssl-devel.

* Tue Oct 20 2026 Simon de Vlieger <cmdr@supakeen.com> - 2026.10-9
- Organize local sources and separate shared and RPi 5 patch ranges.
- Use consistent per-board build directories and document the package layout.

* Tue Oct 20 2026 Simon de Vlieger <cmdr@supakeen.com> - 2026.10-8
- Import Fedora NVMe, 2 GB board revision, and boot partition patches for RPi 5.
- Build RPi 5 separately to preserve the RPi 4 and Radxa patch sets.

* Tue Oct 13 2026 Simon de Vlieger <cmdr@supakeen.com> - 2026.10-7
- Update to U-Boot 2026.10 GA release.
- Update Rockchip DDR blob to v1.25.

* Tue Oct 13 2026 Simon de Vlieger <cmdr@supakeen.com> - 2026.10-6.rc3
- Add Radxa Zero 3 (rk3566) support.

* Sat Sep 05 2026 Simon de Vlieger <cmdr@supakeen.com> - 2026.10-5.rc3
- Enable SPI parent config for letstrust TPM build.

* Thu Sep 03 2026 Simon de Vlieger <cmdr@supakeen.com> - 2026.10-4.rc3
- Enable TPM2 measured boot (EFI TCG2) via Kconfig fragment.
- Add LetsTrust TPM SPI GPIO overlay subpackage for RPi 4.

* Wed Sep 02 2026 Simon de Vlieger <cmdr@supakeen.com> - 2026.10-3.rc3
- Import the disable VBE and SetVariableRT patches from Fedora.

* Wed Sep 02 2026 Simon de Vlieger <cmdr@supakeen.com> - 2026.10-2.rc3
- Import the enable menu patch from Fedora.

* Wed Sep 02 2026 Simon de Vlieger <cmdr@supakeen.com> - 2026.10-0.1.rc3
- Initial package from a clean upstream.
