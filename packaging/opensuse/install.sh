#!/usr/bin/env bash
# Dependency recipe for openSUSE Tumbleweed. Does not change Flatpak or start a game.
set -eu
usage() { printf 'Usage: bash packaging/opensuse/install.sh [--dry-run | --install | --help]\n'; }
(( $# <= 1 )) || { usage >&2; exit 2; }
mode=${1:---dry-run}
case "$mode" in
    --help|-h) usage; exit 0 ;;
    --dry-run|--install) ;;
    *) usage >&2; exit 2 ;;
esac
# Keep all Python extension packages on one interpreter ABI.
packages=(git-core flatpak sway wayvnc grim tigervnc xwayland
          python313 python313-tk python313-evdev python313-opencv python313-numpy
          tesseract-ocr tesseract-ocr-traineddata-eng)
native=(/usr/bin/zypper install --no-recommends "${packages[@]}")
printf 'openSUSE Tumbleweed (x86_64), KDE Plasma Wayland\n'
printf 'System packages: '; printf '%s ' "${native[@]}"; printf '\n'
printf '%s\n' 'Sober (separate, as the desktop user): flatpak install --user flathub org.vinegarhq.Sober'
printf '%s\n' 'From a clean project checkout: /usr/bin/python3.13 app.py'
[[ "$mode" == --install ]] || exit 0

grep -Eq '^ID=("opensuse-tumbleweed"|opensuse-tumbleweed)$' /etc/os-release ||
    { echo 'Install refused: this recipe only supports openSUSE Tumbleweed.' >&2; exit 1; }
[[ $(uname -m) == x86_64 ]] && grep -qw sse4_1 /proc/cpuinfo ||
    { echo 'Install refused: Sober needs x86-64 with SSE4.1 or newer.' >&2; exit 1; }
[[ -x /usr/bin/zypper ]] || { echo 'zypper not found.' >&2; exit 1; }
if (( EUID != 0 )); then
    echo 'No changes made. Review and run the printed zypper command as administrator.' >&2
    exit 1
fi
# Use the ordinary solver confirmation; never accept conflicts or request new repositories.
"${native[@]}"
printf '%s\n' 'Native dependencies ready. Do the Sober and application steps as your ordinary desktop user.'
