#!/usr/bin/env bash
# Pop!_OS / COSMIC: dependency plan and user-local launcher installation.
set -euo pipefail
usage() { echo 'Pop!_OS 26.04 LTS amd64: install.sh [--dry-run|--install|--help]'; }
die() { printf '%s\n' "$*" >&2; exit 1; }

(( $# <= 1 )) || { usage >&2; exit 2; }
case "${1:---dry-run}" in
  --help|-h) usage; exit 0 ;;
  --dry-run|--install) mode=${1:---dry-run} ;;
  *) usage >&2; exit 2 ;;
esac
pkgs=(git flatpak sway wayvnc tigervnc-viewer grim xwayland python3 python3-tk
      python3-evdev python3-opencv python3-numpy tesseract-ocr tesseract-ocr-eng)
printf '%s\n' 'Pop!_OS 26.04 LTS (Resolute), amd64. План:'
printf '  sudo apt-get --no-remove install'; printf ' %s' "${pkgs[@]}"; printf '\n'
printf '%s\n' '  Если Sober ещё не установлен: flatpak install flathub org.vinegarhq.Sober' \
  '  После установки зависимостей: bash packaging/popos/install.sh --install' \
  '  Профиль устанавливает только ярлык текущего пользователя; не вызывает sudo, не устанавливает пакеты и не запускает игру.'
[[ "$mode" == --install ]] || exit 0

[[ -r /etc/os-release ]] || die 'Не найден /etc/os-release.'
. /etc/os-release
[[ "${ID:-}" == pop && "${VERSION_ID:-}" == 26.04 && "${UBUNTU_CODENAME:-}" == resolute ]] ||
  die 'Остановка: профиль только для Pop!_OS 26.04 LTS (resolute).'
(( EUID != 0 )) || die 'Запусти --install от обычного пользователя, не от root.'
[[ "$(/usr/bin/dpkg --print-architecture)" == amd64 && "$(uname -m)" == x86_64 ]] ||
  die 'Sober требует x86-64; ARM не поддерживается.'
grep -qw sse4_1 /proc/cpuinfo || die 'Для Sober нужен CPU с SSE4.1.'
/usr/bin/dpkg --compare-versions "$(uname -r | cut -d- -f1)" ge 5.11 ||
  die 'Для Sober нужно ядро Linux 5.11 или новее.'
missing=()
for pkg in "${pkgs[@]}"; do
  status=$(/usr/bin/dpkg-query -W -f='${db:Status-Status}' "$pkg" 2>/dev/null) || status=''
  [[ "$status" == installed ]] || missing+=("$pkg")
done
(( ${#missing[@]} == 0 )) || die "Не установлены: ${missing[*]}. См. команду APT выше."
/usr/bin/flatpak info org.vinegarhq.Sober >/dev/null 2>&1 ||
  die 'Установи Sober из Flathub от своего пользователя и повтори.'
/usr/bin/python3 -B -c 'import cv2, evdev, numpy, tkinter' || die 'Проверь системные Python-пакеты.'
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)
[[ -f "$root/app.py" && -f "$root/install.py" ]] || die 'Не найдена рабочая копия Nectar Macro.'
/usr/bin/python3 -B "$root/install.py"
