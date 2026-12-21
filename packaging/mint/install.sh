#!/usr/bin/env bash
# Runtime dependencies from Ubuntu Noble; only --install can change user files.
set -euo pipefail
app=org.vinegarhq.Sober
deps=(git flatpak sway wayvnc tigervnc-viewer grim xwayland python3 python3-tk
      python3-evdev python3-opencv python3-numpy tesseract-ocr tesseract-ocr-eng)
fail() { printf '%s\n' "$*" >&2; exit 1; }
plan() {
  printf '%s\n' 'План для Linux Mint 22.x (Ubuntu Noble, не LMDE). Ничего не изменено.' 'Системные зависимости, если их нет (команда для администратора):'
  printf '  apt install'; printf ' %s' "${deps[@]}"; printf '\n'
  printf '%s\n' "Если Sober отсутствует: flatpak install --user flathub $app" 'Ярлык в меню: /usr/bin/python3 -B install.py' 'Не устанавливает Cinnamon/Wayland, драйверы, системные пакеты и не запускает игру.'
}
if (( $# > 1 )); then echo 'Ожидается один параметр.' >&2; exit 2; fi
case "${1:---dry-run}" in
  --dry-run) plan; exit 0 ;;
  -h|--help) echo 'bash packaging/mint/install.sh [--dry-run | --install]'; exit 0 ;;
  --install) ;;
  *) echo 'Неизвестный параметр; см. --help.' >&2; exit 2 ;;
esac
[[ -r /etc/os-release ]] || fail 'Нет /etc/os-release.'
# System-supplied, not overridable through an environment variable.
. /etc/os-release
[[ ${ID:-} == linuxmint && ${VERSION_ID:-} =~ ^22([.][0-9]+)*$ && ${UBUNTU_CODENAME:-} == noble ]] ||
  fail 'Нужен Linux Mint 22.x на базе Ubuntu Noble; другие системы и LMDE исключены.'
(( EUID != 0 )) || fail 'Запусти из обычной учётной записи, без sudo.'
[[ $(uname -m) == x86_64 ]] && grep -qw sse4_1 /proc/cpuinfo || fail 'Для Sober нужен x86-64 с SSE4.1.'
dpkg --compare-versions "$(uname -r | cut -d- -f1)" ge 5.11 || fail 'Для Sober требуется Linux 5.11 или новее.'
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)
[[ -r $root/app.py && -r $root/install.py ]] || fail 'Профиль должен находиться внутри проекта Nectar Macro.'
for bundled in sway wayvnc vncviewer; do
  [[ ! -e $root/usr/bin/$bundled ]] || fail 'Используй чистую копию проекта без локальных usr/bin из другой системы.'
done
missing=()
for pkg in "${deps[@]}"; do
  [[ $(dpkg-query -W -f='${db:Status-Status}' "$pkg" 2>/dev/null) == installed ]] || missing+=("$pkg")
done
if (( ${#missing[@]} )); then
  printf 'Недостающие пакеты; команда для администратора: apt install' >&2
  printf ' %s' "${missing[@]}" >&2; printf '\n' >&2; exit 1
fi
for binary in sway wayvnc vncviewer grim flatpak tesseract; do
  command -v "$binary" >/dev/null || fail "Не найдена команда: $binary"
done
/usr/bin/python3 -I -B -c 'import cv2, evdev, numpy, tkinter' || fail 'Не все Python-модули доступны системному Python.'
tesseract --list-langs 2>/dev/null | grep -Fx eng >/dev/null || fail 'Tesseract не видит английскую модель.'
if ! flatpak info --user "$app" >/dev/null 2>&1 && ! flatpak info --system "$app" >/dev/null 2>&1; then
  if ! flatpak remotes --user --columns=name,url | awk '$1=="flathub" && $2 ~ /^https:\/\/(dl\.)?flathub\.org\/repo\/?$/ {ok=1} END {exit !ok}'; then
    fail 'Нет официального пользовательского Flathub. Установи Sober через Менеджер программ Mint и повтори --install.'
  fi
  flatpak install --user flathub "$app"
fi
/usr/bin/python3 -B "$root/install.py"
echo 'Профиль Mint готов. Игра не запущена; работа на конкретном графическом сеансе требует проверки.'
