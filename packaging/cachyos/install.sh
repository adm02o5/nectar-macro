#!/usr/bin/env bash
# CachyOS dependencies + per-user Sober setup; no-argument usage is read-only.
set -euo pipefail

usage() { printf '%s\n' 'Usage: bash packaging/cachyos/install.sh [--dry-run|--install|--help]'; }
fail() { printf '%s\n' "$*" >&2; exit 1; }
(( $# <= 1 )) || { usage >&2; exit 2; }
case "${1:---dry-run}" in
    --help|-h) usage; exit 0 ;;
    --dry-run) install=0 ;;
    --install) install=1 ;;
    *) usage >&2; exit 2 ;;
esac

packages=(git flatpak sway wayvnc tigervnc grim python tk xorg-xwayland python-evdev python-opencv python-numpy tesseract tesseract-data-eng)
app=org.vinegarhq.Sober
printf '%s\n' 'CachyOS rolling · x86-64 · Plasma Wayland'
printf 'Системные зависимости (на уже обновлённой системе):\n  sudo pacman -S --needed'
printf ' %s' "${packages[@]}"; printf '\n'
printf 'Если Sober ещё не установлен: flatpak install --user flathub %s\n' "$app"
printf '%s\n' 'Запуск панели вручную: python app.py'
(( install )) || exit 0

# Do not run the project or install Flatpaks as root. System package changes
# belong to the operator and are never silently chained to this installer.
(( EUID != 0 )) || fail 'Запускайте профиль обычным пользователем; sudo нужен только для отдельно показанной команды pacman.'
[[ -r /etc/os-release ]] || fail 'Не удалось определить дистрибутив.'
if ! ( . /etc/os-release; [[ ${ID:-} == cachyos ]] ); then
    fail 'Этот профиль предназначен только для CachyOS (ID=cachyos).'
fi
[[ $(uname -m) == x86_64 ]] || fail 'Sober требует x86-64.'
grep -qw sse4_1 /proc/cpuinfo || fail 'Для Sober требуется SSE4.1.'
release=$(uname -r)
if [[ $release =~ ^([0-9]+)\.([0-9]+) ]]; then
    (( 10#${BASH_REMATCH[1]} > 5 || (10#${BASH_REMATCH[1]} == 5 && 10#${BASH_REMATCH[2]} >= 11) )) || fail 'Для Sober требуется Linux 5.11 или новее.'
else
    fail 'Не удалось определить версию ядра.'
fi
command -v pacman >/dev/null || fail 'Не найден pacman.'
missing=()
for pkg in "${packages[@]}"; do pacman -Qq "$pkg" >/dev/null 2>&1 || missing+=("$pkg"); done
if (( ${#missing[@]} )); then
    printf 'Установите недостающие пакеты вручную, затем повторите --install:\n  sudo pacman -S --needed' >&2
    printf ' %s' "${missing[@]}" >&2; printf '\n' >&2; exit 1
fi
if flatpak info "$app" >/dev/null 2>&1; then
    printf 'Sober уже установлен. Ничего не меняю.\n'
    exit 0
fi
# Do not add repositories silently or accept an unrelated remote named flathub.
flatpak remotes --user --columns=name,url | awk -F '\t' '$1 == "flathub" && $2 ~ /^https:\/\/(dl\.flathub\.org|flathub\.org)\/repo\/?$/ { found=1 } END { exit !found }' ||
    fail 'Пользовательский Flathub не настроен или адрес не распознан. См. packaging/cachyos/README.md.'
flatpak install --user flathub "$app"
printf '%s\n' 'Sober установлен. Макрос и игра не запускались.'
