# File: packaging/dock-launcher.spec
#
# Pacchetto RPM del dock per Fedora (GNOME). Si costruisce con build_rpm.py,
# che passa dock_version, dock_release e i sorgenti di git.
# Python e PySide6 sono quelli di Fedora. I file stanno in
# /usr/share/dock-launcher; "installed-rpm" dice al dock che gira dal pacchetto.

%global uuid dock-launcher@deartibusnovis.github.io

Name:           dock-launcher
Version:        %{dock_version}
Release:        %{dock_release}
Summary:        Dock con icone che si ingrandiscono, cartelle a comparsa e plugin
License:        MIT
URL:            https://github.com/deartibusnovis/dock-launcher
Source0:        dock-launcher.tar
BuildArch:      noarch

Requires:       python3
Requires:       python3-pyside6 >= 6.12
Requires:       qt6-qtsvg
Requires:       xorg-x11-server-Xwayland
Requires:       libX11
Requires:       libXext
Requires:       hicolor-icon-theme
Recommends:     qt6-qtmultimedia

%description
Dock Launcher e' una barra con app, file, link, cartelle a comparsa e plugin
(appunti, programmi installati, avvio automatico). Su GNOME l'estensione
inclusa mostra le app aperte e registra le scorciatoie globali.

%prep
%setup -q -c

%build

%install
D=%{buildroot}%{_datadir}
install -d $D/dock-launcher/plugins $D/dock-launcher/gnome-extension $D/gnome-shell/extensions
install -p -m 644 *.py dock.example.linux.json CHANGELOG.md $D/dock-launcher/
rm $D/dock-launcher/build.py $D/dock-launcher/build_rpm.py $D/dock-launcher/winapi.py \
   $D/dock-launcher/tasks.py $D/dock-launcher/tlb_import.py
install -p -m 644 plugins/*.py $D/dock-launcher/plugins/
install -p -m 644 gnome-extension/install.py $D/dock-launcher/gnome-extension/
cp -r gnome-extension/%{uuid} $D/gnome-shell/extensions/
echo "%{version}-%{release}" > $D/dock-launcher/installed-rpm
install -D -p -m 755 packaging/dock-launcher %{buildroot}%{_bindir}/dock-launcher
install -D -p -m 644 packaging/dock-launcher.desktop $D/applications/dock-launcher.desktop
install -D -p -m 644 packaging/dock-launcher.svg $D/icons/hicolor/scalable/apps/dock-launcher.svg

%files
%license LICENSE
%doc README.md
%{_bindir}/dock-launcher
%{_datadir}/dock-launcher/
%{_datadir}/applications/dock-launcher.desktop
%{_datadir}/icons/hicolor/scalable/apps/dock-launcher.svg
%dir %{_datadir}/gnome-shell
%dir %{_datadir}/gnome-shell/extensions
%{_datadir}/gnome-shell/extensions/%{uuid}/
