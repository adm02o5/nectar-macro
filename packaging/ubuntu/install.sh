#!/usr/bin/env bash
# Ubuntu Noble profile: planning is safe on any host. Only --install may change packages.
set -eu
usage() { printf '%s\n' 'Ubuntu 24.04 LTS amd64: install.sh [--dry-run|--install|--help]'; }
if (( $# > 1 )); then usage >&2; exit 2; fi
case "${1:---dry-run}" in
  --help|-h) usage; exit 0 ;;
  --dry-run) mode=plan ;;
  --install) mode=install ;;
  *) usage >&2; exit 2 ;;
esac

packages=(git flatpak sway wayvnc tigervnc-viewer grim xwayland
          python3 python3-tk python3-evdev python3-opencv python3-numpy
          tesseract-ocr tesseract-ocr-eng)
apt_cmd=(/usr/bin/apt-get --no-remove --no-install-recommends install "${packages[@]}")
printf '%s\n' 'Ubuntu 24.04 LTS · amd64 · профили APT main + universe'
printf '  sudo'; printf ' %q' "${apt_cmd[@]}"; printf '\n'
printf '%s\n' '  Далее от обычного пользователя: flatpak install --user flathub org.vinegarhq.Sober' \
       '  После проверки требований в README: /usr/bin/python3 app.py'
if [[ "$mode" == plan ]]; then
  printf '%s\n' 'Только план: APT, Flatpak и игра не запускались.'
  exit 0
fi

if [[ ! -r /etc/os-release ]]; then echo 'Не найден /etc/os-release.' >&2; exit 1; fi
# Trusted system file; never source an override from the project or environment.
. /etc/os-release
if [[ "${ID:-}" != ubuntu || "${VERSION_ID:-}" != 24.04 ]]; then
  echo 'Установка остановлена: требуется Ubuntu 24.04 (Noble).' >&2; exit 1
fi
if [[ ! -x /usr/bin/apt-get || ! -x /usr/bin/dpkg || "$(/usr/bin/dpkg --print-architecture)" != amd64 ]]; then
  echo 'Нужна Ubuntu с APT и пользовательским пространством amd64.' >&2; exit 1
fi
if ! grep -qw sse4_1 /proc/cpuinfo; then echo 'Sober требует SSE4.1 на x86-64.' >&2; exit 1; fi
if ! /usr/bin/dpkg --compare-versions "$(uname -r | cut -d- -f1)" ge 5.11; then
  echo 'Sober требует ядро Linux не ниже 5.11.' >&2; exit 1
fi
# Let APT validate all candidates together before any privileged operation.
if ! "${apt_cmd[0]}" -s "${apt_cmd[@]:1}"; then
  echo 'APT не разрешил зависимости. Проверьте индексы main и universe; источники не изменены.' >&2; exit 1
fi
if (( EUID == 0 )); then "${apt_cmd[@]}"
else
  [[ -x /usr/bin/sudo ]] || { echo 'Попросите администратора выполнить показанную команду APT.' >&2; exit 1; }
  /usr/bin/sudo -- "${apt_cmd[@]}"
fi
printf '%s\n' 'Зависимости установлены. Сам Sober, графическая сессия и игра не запускались.'
