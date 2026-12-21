# Ubuntu 24.04 LTS (Noble), amd64

Профиль зависимостей для обычной Ubuntu или Kubuntu 24.04 под Wayland. Не десятая копия приложения: запускается тот же `app.py`. Ubuntu 22.04, другие выпуски, ARM, X11 и производные с другим `ID` не входят в проверяемую цель.

## Быстрый старт

Из корня **свежего** checkout (не копируйте `usr/` и бинарный `bee-camera` с Arch):

```bash
bash packaging/ubuntu/install.sh --dry-run
bash packaging/ubuntu/install.sh --install
```

Без аргументов скрипт только печатает план. При `--install` проверяет выпуск, архитектуру, SSE4.1 и ядро, моделирует транзакцию APT, затем запускает её с обычным подтверждением APT; только эта транзакция может запросить sudo. Запрещено удаление пакетов в транзакции. Не добавляет репозитории и не меняет ACL, группы, драйверы, конфигурацию или файлы игры. Нужны включённый **universe**, актуальные APT-индексы и доступ к стандартным репозиториям.

Отдельно, **как обычный пользователь**: проверьте `flatpak remotes --user`. Если Flathub отсутствует, сначала настройте его по [инструкции Flatpak](https://flatpak.org/setup/Ubuntu) для пользовательской установки. Затем:

```bash
flatpak install --user flathub org.vinegarhq.Sober
/usr/bin/python3 -c 'import cv2, evdev, numpy, tkinter'
tesseract --list-langs  # должен присутствовать eng
/usr/bin/python3 app.py
```

Для первого входа самостоятельно откройте Sober, завершите настройку и закройте его; не запускайте игру из root-сессии. Для приложения нужен обычный графический сеанс Wayland, Xwayland для Tk и доступ к выбранной физической клавиатуре. Автообновление приложения описано в [общем README](../../README.md#установка).

## Что отличается от Arch

- Изолированный Sway использует локальный UNIX-сокет wayvnc: штатный **0.7.2** из Noble принимает `--unix-socket /путь/к/game.sock` (`-S` отдельно указывает на управляющий сокет). Общая версия макроса передаёт явный флаг Unix-сокета; **не** переключайте VNC на TCP. [Ubuntu manpage](https://manpages.ubuntu.com/manpages/noble/man1/wayvnc.1.html) · [Код wayvnc 0.7.2](https://github.com/any1/wayvnc/blob/v0.7.2/src/main.c#L1447-L1453).
- Запускайте `/usr/bin/python3 app.py`. Для ярлыка можно выполнить `/usr/bin/python3 install.py`. Резервный просмотрщик входит в `tigervnc-viewer`. Для **необязательной** сборки нативного просмотрщика нужны `build-essential pkg-config libsdl2-dev libwayland-dev libvncserver-dev`; затем `sh build-camera.sh` от обычного пользователя.
- [Требования Sober](https://vinegarhq.org/Sober/Installation.html): x86-64 c SSE4.1, ядро ≥ 5.11, OpenGL ES ≥ 3.0. Рекомендуются SSE4.2 и Vulkan 1.1. Графический драйвер и работу GPU скрипт не проверяет.

**Уровень проверки:** названия зависимостей сверены с официальными индексами Noble для amd64 ([main](https://archive.ubuntu.com/ubuntu/dists/noble/main/binary-amd64/), [universe](https://archive.ubuntu.com/ubuntu/dists/noble/universe/binary-amd64/)); план и защитные проверки протестированы без установки. Это **не** подтверждение сборки или прохождения игрового цикла на Ubuntu.
