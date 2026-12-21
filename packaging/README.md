# Nectar Macro на Linux

Одно приложение, десять установочных профилей. Каждая строка ведёт к инструкции с командами для конкретного дистрибутива.

| Дистрибутив | Профиль | Игровая проверка |
| --- | --- | --- |
| Arch Linux | [Arch](arch/README.md) | Пока не проверено на чистой Arch |
| CachyOS | [CachyOS](cachyos/README.md) | На рабочей сборке: 3 цикла Pine подряд; новую установку не прогоняли |
| Debian | [Debian](debian/README.md) | Не проверено |
| EndeavourOS | [EndeavourOS](endeavouros/README.md) | Не проверено |
| Fedora Workstation / KDE | [Fedora](fedora/README.md) | Не проверено |
| Linux Mint | [Mint](mint/README.md) | Не проверено |
| Manjaro | [Manjaro](manjaro/README.md) | Не проверено |
| Pop!_OS | [Pop!_OS](popos/README.md) | Не проверено |
| openSUSE Tumbleweed | [Tumbleweed](opensuse/README.md) | Не проверено |
| Ubuntu / Kubuntu | [Ubuntu](ubuntu/README.md) | Не проверено |

Из корня проекта запусти профиль с `--dry-run`, например:

```bash
bash packaging/ubuntu/install.sh --dry-run
```

Без аргументов этот же скрипт только показывает план. **Перед `--install` прочти README профиля:** один профиль ставит системные зависимости, другой проверяет готовые зависимости и предлагает Sober для текущего пользователя. Скрипты не открывают игру и не выдают доступ ко всем устройствам ввода. Пробный запуск пакетов не подтверждает работу Sober, видеодрайвера и маршрутов.

Используй чистую копию проекта, без бинарников из чужой системы в `usr/` и без чужого `bee-camera`. Для ярлыка запускай `install.py` тем же системным Python, которым открываешь `app.py`. Макрос подключается к WayVNC через приватный Unix-сокет; не заменяй его TCP-портом. Перед первым открытием можно отключить автообновление: `touch .no-update`.

Тест интерфейса профилей, без установки и без сети: `bash packaging/test_profiles.sh`.
