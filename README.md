# Nectar Macro

Экспериментальный макрос для Bee Swarm Simulator под Arch Linux, KDE Plasma Wayland и Sober (Flatpak). Версии для Windows пока нет.

## Установка

```bash
sudo pacman -S --needed git flatpak sway wayvnc tigervnc grim python tk xorg-xwayland python-evdev python-opencv python-numpy tesseract tesseract-data-eng
flatpak install flathub org.vinegarhq.Sober
git clone https://github.com/adm02o5/nectar-macro.git
cd nectar-macro
python install.py
python app.py
```

Войдите в Roblox через Sober и закройте его до нажатия «Старт». Выберите доступную клавиатуру в настройках. F2 ставит на паузу, F1 продолжает, F3 останавливает. Начните с одного цикла Pine Tree Forest. Для других полей может потребоваться калибровка. Подробнее в [инструкции](README.txt).

## Автообновление

При открытии приложение получает и запускает свежий код из ветки main этого репозитория без дополнительного подтверждения. Для отключения создайте файл `.no-update` в папке проекта до запуска. ZIP без папки .git не обновляется. Локальные изменения отслеживаемых файлов блокируют обновление. Настройки, планы, журнал и пользовательский шаблон хранятся отдельно в папке приложения. Системные зависимости автоматически не меняются.

Исходники маршрутов и ссылки на изображения указаны в [инструкции](README.txt), [списке полей](stamps/SOURCES.txt) и [списке объектов](task_icons/SOURCES.txt).
