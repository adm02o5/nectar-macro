#!/usr/bin/env bash
# Dependency and per-user Sober setup for mutable Fedora, not Atomic Desktops.
set -euo pipefail
export LC_ALL=C
die() { printf '%s\n' "$*" >&2; exit 1; }
usage() { echo 'Usage: bash packaging/fedora/install.sh [--dry-run|--install|--help]'; }
(( $# <= 1 )) || { usage >&2; exit 2; }
mode=${1:---dry-run}
case "$mode" in --help|-h) usage; exit 0;; --dry-run|--install) ;; *) usage >&2; exit 2;; esac

packages=(git flatpak sway wayvnc tigervnc grim xorg-x11-server-Xwayland
          python3 python-unversioned-command python3-tkinter python3-numpy
          python3-opencv python3-evdev tesseract tesseract-langpack-eng
          gcc kernel-headers libxkbcommon-devel pkgconf-pkg-config sdl2-compat-devel wayland-devel libvncserver-devel)
app=org.vinegarhq.Sober
echo 'Fedora Linux 44/45 · Workstation / KDE (mutable) · x86_64'
echo 'System RPMs (an administrator runs this command separately):'
printf '  dnf install'; printf ' %s' "${packages[@]}"; printf '\n'
echo "If Sober is absent: flatpak install --user flathub $app"
if [[ "$mode" == --dry-run ]]; then
    echo 'Preview only. No package manager, game or network command was run.'
    exit 0
fi

[[ -r /etc/os-release ]] || die 'Cannot identify the host.'
. /etc/os-release
[[ ${ID:-} == fedora ]] || die 'Not Fedora; stopped before installing anything.'
case "${VERSION_ID:-}" in 44|45) ;; *) die 'Target releases: Fedora 44 and 45 only.';; esac
[[ ! -e /run/ostree-booted && ! -e /run/bootc ]] || die 'Atomic/image-based systems are not supported.'
case "${VARIANT_ID:-}" in silverblue|kinoite|sericea|onyx|cosmic-atomic|coreos|iot|*-atomic) die 'This is not a mutable Fedora desktop.';; esac
[[ $(uname -m) == x86_64 ]] || die 'Sober requires an x86-64 host.'
grep -qw sse4_1 /proc/cpuinfo || die 'Sober requires at least SSE4.1.'
[[ $EUID != 0 ]] || die 'Do not run this script as root. Install RPMs separately, then retry as your desktop user.'
command -v rpm >/dev/null || die 'rpm is missing.'
missing=()
for p in "${packages[@]}"; do rpm -q --quiet "$p" || missing+=("$p"); done
if (( ${#missing[@]} )); then
    printf 'Missing RPMs. Ask an administrator to run:\n  dnf install' >&2
    printf ' %s' "${missing[@]}" >&2; printf '\n' >&2; exit 1
fi

if ! flatpak info --user "$app" >/dev/null 2>&1 && ! flatpak info --system "$app" >/dev/null 2>&1; then
    remotes=$(flatpak remotes --user --columns=name,url)
    printf '%s\n' "$remotes" | awk '
       $1 == "flathub" && ($2 == "https://dl.flathub.org/repo/" || $2 == "https://dl.flathub.org/repo" ||
                           $2 == "https://flathub.org/repo/" || $2 == "https://flathub.org/repo") {ok=1}
       END {exit !ok}' || die 'Official per-user Flathub remote not found. Configure it manually (see README); nothing added.'
    flatpak install --user flathub "$app"
fi
python3 -B -c 'import tkinter, cv2, numpy, evdev'
tesseract --list-langs | grep -Fxq eng || die 'Tesseract English data not available.'
echo 'Fedora dependencies checked. The game was not started or tested.'
echo 'See packaging/fedora/README.md for the viewer build and the local WayVNC socket requirement.'
