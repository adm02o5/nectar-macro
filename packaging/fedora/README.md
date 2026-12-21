# Fedora Workstation / KDE Plasma

Экспериментальный профиль для обычных RPM-редакций **Fedora 44 и 45, x86‑64**. Fedora Atomic (включая Silverblue/Kinoite), контейнеры в качестве игровой среды и другие версии не заявлены. Код макроса общий; копировать системную папку `usr/` или бинарный `bee-camera` из сборки для Arch не нужно.

## Установка

Из корня **чистой рабочей копии**:

```bash
bash packaging/fedora/install.sh --dry-run
```

Команда только показывает план и не требует Fedora. На целевой системе администратор проверяет и запускает **напечатанную команду DNF**. После установки RPM, от имени обычного пользователя:

```bash
bash packaging/fedora/install.sh --install
bash build-camera.sh
python3 install.py          # необязательно: добавить ярлык
python3 app.py
```

Скрипт сам не вызывает sudo, не добавляет репозитории, не меняет SELinux, группы и права устройств. Установка приложения в существующий пользовательский Flathub интерактивная. Уже установленный пользовательский или системный Sober используется без повторной установки. Если пользовательский Flathub отсутствует, см. [официальные инструкции Flathub для Fedora](https://flathub.org/setup/Fedora). Команда `--install` останавливается до изменений при несовпадении дистрибутива, релиза, архитектуры либо отсутствии нужных RPM. Сборка просмотрщика и создание ярлыка не входят в скрипт и выполняются вручную.

## Что проверить перед первым сбором

* Нужна графическая сессия Wayland, XWayland для Tk и доступ на чтение к выбранной физической клавиатуре. При отсутствии доступа обратитесь к администратору, не открывайте все устройства ввода другим пользователям.
* По [требованиям Sober](https://vinegarhq.org/Sober/Installation.html): ядро Linux ≥5.11, x86‑64 с SSE4.1 и OpenGL ES 3.0; рекомендованы SSE4.2 и Vulkan 1.1. Сначала убедитесь, что Sober открывается самостоятельно, завершите вход и закройте его перед запуском макроса.
* [WayVNC 0.9.1 из Fedora](https://packages.fedoraproject.org/pkgs/wayvnc/wayvnc/fedora-45.html) использует `--unix-socket /путь/к/сокету`. Общая версия макроса использует явный флаг Unix-сокета. Не заменяйте локальный сокет TCP-портом; не отключайте SELinux. Окончательное подтверждение требует проверки графической сессии на самой Fedora.
* Для ручного обновления создайте `.no-update` в корне проекта **перед** первым запуском; см. [README](../../README.md). Fedora-профиль не проверяет учётную запись, запуск игры и прохождение маршрутов.

Проверены названия RPM по каталогу проекта Fedora: [Sway](https://packages.fedoraproject.org/pkgs/sway/sway/), [TigerVNC (vncviewer)](https://packages.fedoraproject.org/pkgs/tigervnc/tigervnc/), [OpenCV/Python](https://packages.fedoraproject.org/pkgs/opencv/python3-opencv/), [английские данные OCR](https://packages.fedoraproject.org/pkgs/tesseract-tessdata/tesseract-langpack-eng/), [SDL2 для сборки](https://packages.fedoraproject.org/pkgs/sdl2-compat/sdl2-compat-devel/). Установщик проверен без изменения системы; установка Fedora и игровой прогон в этот тест не входили.
