#!/usr/bin/env bash
# Debian 13 (trixie), amd64. Only --install may change the system.
set -euo pipefail

usage() { printf 'Usage: %s [--dry-run | --install | --help]\n' "$0"; }
die() { printf '%s\n' "$*" >&2; exit 1; }
(( $# <= 1 )) || { usage >&2; exit 2; }
case "${1:---dry-run}" in
    --dry-run) mode=plan ;;
    --install) mode=apply ;;
    --help|-h) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
esac

packages=(
    git flatpak sway wayvnc tigervnc-viewer grim xwayland
    python3 python3-tk python3-evdev python3-opencv python3-numpy
    tesseract-ocr tesseract-ocr-eng
    build-essential pkgconf libsdl2-dev libwayland-dev libvncserver-dev
)
plan() {
    printf 'Debian 13 amd64 — native dependencies for Nectar Macro:\n'
    printf '  apt-get --no-remove install'; printf ' %q' "${packages[@]}"; printf '\n'
    printf '%s\n' 'Separately as your normal user, if needed: flatpak install flathub org.vinegarhq.Sober'
    printf '%s\n' 'From the source directory: sh build-camera.sh ; /usr/bin/python3 app.py'
}
plan
[[ $mode == apply ]] || exit 0

[[ -r /etc/os-release ]] || die 'Cannot identify Debian from /etc/os-release.'
# This is the system release file, not a user-supplied env file.
. /etc/os-release
[[ ${ID:-} == debian && ${VERSION_ID:-} == 13 ]] || die 'Only Debian 13 (trixie) is supported by this profile.'
[[ $(uname -m) == x86_64 && $(/usr/bin/dpkg --print-architecture) == amd64 ]] || die 'Sober needs native x86_64 / Debian amd64.'
grep -qw sse4_1 /proc/cpuinfo || die 'Sober needs SSE4.1 or newer.'
/usr/bin/dpkg --compare-versions "$(uname -r | cut -d- -f1)" ge 5.11 || die 'Sober needs Linux 5.11 or newer.'
[[ -x /usr/bin/apt-get ]] || die 'apt-get is unavailable.'
(( EUID != 0 )) || die 'Run as a normal desktop user; only apt-get needs administrator privileges.'
# Solve first, before any privileged operation. Never enable repositories or remove packages.
/usr/bin/apt-get --simulate --no-remove install "${packages[@]}" >/dev/null || die 'APT cannot resolve dependencies. Check your Debian repositories and package index.'
[[ -x /usr/bin/sudo ]] || die 'Ask the Debian administrator to run the apt-get command printed above.'
/usr/bin/sudo -- /usr/bin/apt-get --no-remove install "${packages[@]}"
printf '%s\n' 'Debian packages installed. Sober, the camera build and GUI start remain manual (see README).'
