#!/usr/bin/env bash
# Manjaro Stable x86_64; show a plan unless explicitly asked to install.
set -euo pipefail
pkgs=(git flatpak sway wayvnc tigervnc grim xorg-xwayland python tk python-evdev python-opencv python-numpy tesseract tesseract-data-eng)
app=org.vinegarhq.Sober
usage() { printf 'Usage: bash packaging/manjaro/install.sh [--dry-run|--install|--help]\n'; }
fail() { printf '%s\n' "$*" >&2; exit 1; }
plan() {
    printf '%s\n' 'Manjaro Stable x86_64 · KDE Plasma Wayland' 'На актуальной Manjaro, из её собственных репозиториев:'
    printf '  pacman -S --needed'; printf ' %s' "${pkgs[@]}"; printf '\n'
    printf '%s\n' 'При необходимости: flatpak install --user flathub org.vinegarhq.Sober' 'Пользовательский ярлык: python3 install.py' 'Скрипт не запускает игру и не переключает ветку Manjaro.'
}
(( $# <= 1 )) || { usage >&2; exit 2; }
case "${1:---dry-run}" in
  --help|-h) usage; exit 0 ;;
  --dry-run) plan; exit 0 ;;
  --install) ;;
  *) usage >&2; exit 2 ;;
esac
[[ -r /etc/os-release ]] && ( . /etc/os-release; [[ ${ID:-} == manjaro ]] ) || fail 'Этот профиль только для Manjaro Linux (ID=manjaro).'
(( EUID != 0 )) || fail 'Запустите --install обычным пользователем, не через sudo.'
command -v pacman-mirrors >/dev/null && [[ $(pacman-mirrors --get-branch) == stable ]] || fail 'Профиль требует ветку stable. Ветки автоматически не переключаются.'
[[ $(uname -m) == x86_64 ]] || fail 'Sober требует x86_64.'
release=$(uname -r)
[[ $release =~ ^([0-9]+)\.([0-9]+) ]] && (( 10#${BASH_REMATCH[1]} > 5 || (10#${BASH_REMATCH[1]} == 5 && 10#${BASH_REMATCH[2]} >= 11) )) || fail 'Для Sober требуется ядро Linux 5.11 или новее.'
grep -qw sse4_1 /proc/cpuinfo || fail 'Для Sober требуется SSE4.1.'
command -v pacman >/dev/null || fail 'Отсутствует pacman.'
missing=(); for p in "${pkgs[@]}"; do pacman -Q "$p" >/dev/null 2>&1 || missing+=("$p"); done
if (( ${#missing[@]} )); then
    printf '%s\n' 'Для обновлённой Manjaro попросите администратора установить недостающие пакеты:' >&2
    printf '  pacman -S --needed' >&2; printf ' %s' "${missing[@]}" >&2; printf '\n' >&2
    exit 1
fi
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)
[[ -r $root/app.py && -r $root/install.py ]] || fail 'Не найден полный проект Nectar Macro.'
/usr/bin/python3 -B -c 'import tkinter, cv2, evdev, numpy' || fail 'Проверьте Python-пакеты Manjaro.'
if ! flatpak info --user "$app" >/dev/null 2>&1 && ! flatpak info --system "$app" >/dev/null 2>&1; then
    flatpak remotes --user --columns=name,url | awk '$1=="flathub" && $2 ~ /^https:\/\/(dl\.)?flathub\.org\/repo\/?$/ {ok=1} END {exit !ok}' || fail 'Нет официального пользовательского Flathub. Настройте его вручную и повторите --install.'
    flatpak install --user flathub "$app"
fi
/usr/bin/python3 -B "$root/install.py"
printf '%s\n' 'Пользовательский ярлык готов. Панель и игра не запущены.'
