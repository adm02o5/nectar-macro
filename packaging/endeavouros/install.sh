#!/usr/bin/env bash
# EndeavourOS (ID=endeavouros). Preview is inert even on another distribution.
set -euo pipefail
pkgs=(git flatpak sway wayvnc tigervnc grim xorg-xwayland python tk python-evdev python-opencv python-numpy tesseract tesseract-data-eng)
show_plan() {
  printf '%s\n' 'EndeavourOS rolling x86_64 (KDE Plasma Wayland) — план, без изменений.' '1. На актуальной системе администратору при необходимости:'
  printf '   pacman -S --needed'; printf ' %s' "${pkgs[@]}"; printf '\n'
  printf '%s\n' '2. Если Sober ещё не установлен: flatpak install --user flathub org.vinegarhq.Sober' '3. Добавить ярлык в меню текущего пользователя: /usr/bin/python3 install.py (из корня проекта).'
}
if (( $# > 1 )); then echo 'Ожидается один параметр: --dry-run или --install.' >&2; exit 2; fi
case "${1:---dry-run}" in
  --dry-run) show_plan; exit ;;
  --help|-h) echo 'bash packaging/endeavouros/install.sh [--dry-run|--install]'; exit ;;
  --install) ;;
  *) echo 'Неизвестный параметр; см. --help.' >&2; exit 2 ;;
esac
. /etc/os-release
[[ ${ID:-} == endeavouros ]] || { echo 'Только для EndeavourOS (ID=endeavouros).' >&2; exit 1; }
[[ $(uname -m) == x86_64 ]] || { echo 'Sober требует x86_64.' >&2; exit 1; }
(( EUID != 0 )) || { echo 'Запусти без root: Sober и ярлык принадлежат пользователю.' >&2; exit 1; }
kernel=$(uname -r); major=${kernel%%.*}; rest=${kernel#*.}; minor=${rest%%[!0-9]*}
[[ $major =~ ^[0-9]+$ && $minor =~ ^[0-9]+$ ]] && ((major > 5 || (major == 5 && minor >= 11))) || { echo 'Нужно ядро Linux 5.11 или новее.' >&2; exit 1; }
grep -qw sse4_1 /proc/cpuinfo || { echo 'Процессор не сообщает SSE4.1.' >&2; exit 1; }
command -v pacman >/dev/null || { echo 'Не найден pacman.' >&2; exit 1; }
missing=()
for p in "${pkgs[@]}"; do pacman -Q "$p" >/dev/null 2>&1 || missing+=("$p"); done
if (( ${#missing[@]} )); then
  printf 'Попроси администратора установить зависимости на актуальной EndeavourOS: pacman -S --needed' >&2
  printf ' %s' "${missing[@]}" >&2; printf '\n' >&2; exit 1
fi
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)
[[ -r $root/app.py && -r $root/install.py ]] || { echo 'Не найден корень распакованного проекта.' >&2; exit 1; }
/usr/bin/python3 -B -c 'import cv2, evdev, numpy, tkinter'
if ! flatpak info --user org.vinegarhq.Sober >/dev/null 2>&1 && ! flatpak info --system org.vinegarhq.Sober >/dev/null 2>&1; then
  if ! flatpak remotes --user --columns=name,url | awk '$1=="flathub" && $2 ~ /^https:\/\/(dl\.)?flathub\.org\/repo\/?$/ {ok=1} END {exit !ok}'; then
    echo 'Не найден официальный пользовательский Flathub. Настрой его вручную: https://flathub.org/setup/Arch' >&2; exit 1
  fi
  flatpak install --user flathub org.vinegarhq.Sober
fi
/usr/bin/python3 -B "$root/install.py"
echo 'Готово. Панель и игра не запущены.'
