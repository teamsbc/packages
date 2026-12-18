%global dist_version %{fedora}

%global selinuxtype targeted
%global modulename teamsbc

Name:           teamsbc-selinux
Version:        %{dist_version}
Release:        13
Summary:        TeamSBC SELinux policies 

License:        MIT

Source2:        %{modulename}.te
Source3:        %{modulename}.fc

Provides:       teamsbc-selinux(%{version}) = %{release}

BuildArch:      noarch

Requires:       selinux-policy-%{selinuxtype}
Requires(post): selinux-policy-%{selinuxtype}

BuildRequires:  selinux-policy-devel
%{?selinux_requires_min}

%description
TeamSBC SELinux policy files.

%prep

%build
mkdir selinux
cp -p %{SOURCE2} ./
cp -p %{SOURCE3} ./

make -f /usr/share/selinux/devel/Makefile %{modulename}.pp
bzip2 -9 %{modulename}.pp

%pre
%selinux_relabel_pre -s %{selinuxtype}

%install
install -D -m 0644 %{modulename}.pp.bz2 %{buildroot}%{_datadir}/selinux/packages/%{selinuxtype}/%{modulename}.pp.bz2

%check

%files
%{_datadir}/selinux/packages/%{selinuxtype}/%{modulename}.pp.bz2
%ghost %verify(not md5 size mode mtime) %{_sharedstatedir}/selinux/%{selinuxtype}/active/modules/200/%{modulename}

%post
%selinux_modules_install -s %{selinuxtype} %{_datadir}/selinux/packages/%{selinuxtype}/%{modulename}.pp.bz2

%posttrans
%selinux_relabel_post -s %{selinuxtype}

%postun
if [ $1 -eq 0 ]; then
    %selinux_modules_uninstall -s %{selinuxtype} %{modulename}
fi

%changelog
* Fri Dec 18 2026 Simon de Vlieger <cmdr@supakeen.com> - %{fedora}-13
- Allow networkctl to traverse /var/lib/systemd for persistent storage.

* Fri Dec 18 2026 Simon de Vlieger <cmdr@supakeen.com> - %{fedora}-12
- Allow networkctl to connect to systemd-networkd for persistent storage.

* Sun Dec 6 2026 Simon de Vlieger <cmdr@supakeen.com> - %{fedora}-11
- Label the shared networkctl binary for the systemd-networkd domain transition.

* Thu Nov 12 2026 Simon de Vlieger <cmdr@supakeen.com> - %{fedora}-10
- Allow systemd-homed to inspect tmpfs files during UID allocation.

* Sun Oct 18 2026 Simon de Vlieger <cmdr@supakeen.com> - %{fedora}-9
- Allow sysupdate, bless-boot, and systemd-pull to access removable boot media.

* Wed Oct 14 2026 Simon de Vlieger <cmdr@supakeen.com> - %{fedora}-8
- Allow systemd-importd to download and manage system extension images.

* Sat Oct 3 2026 Simon de Vlieger <cmdr@supakeen.com> - %{fedora}-7
- More fixes for sysupdate.

* Sat Oct 3 2026 Simon de Vlieger <cmdr@supakeen.com> - %{fedora}-6
- More systemd-importd fixes for block devices.

* Sat Oct 3 2026 Simon de Vlieger <cmdr@supakeen.com> - %{fedora}-5
- More systemd-importd fixes for cURL.

* Sat Oct 3 2026 Simon de Vlieger <cmdr@supakeen.com> - %{fedora}-4
- Allow systemd-importd to read dosfs_t as well, allow it access to /proc/net
  for cURL, and allow it access to memfds.

* Sat Oct 3 2026 Simon de Vlieger <cmdr@supakeen.com> - %{fedora}-3
- Allow systemd-importd to write to the dosfs_t so it can update UKIs.

* Sat Oct 3 2026 Simon de Vlieger <cmdr@supakeen.com> - %{fedora}-2
- Allow systemd-sysupdate to read its keyring file in /usr.

* Wed Jun 17 2026 Simon de Vlieger <cmdr@supakeen.com> - %{fedora}-1
- Allow systemd-bless-boot to move files around in the ESP.
