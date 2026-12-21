"""Ярлык запускает приложение из текущей папки без копирования настроек."""
import os
import sys
from pathlib import Path

root = Path(__file__).resolve().parent
apps = Path(os.environ.get("XDG_DATA_HOME") or Path.home()/".local/share") / "applications"
apps.mkdir(parents=True, exist_ok=True)
path = str(root / "app.py")
python = os.path.abspath(sys.executable)
if any(c in value for value in (path, python) for c in '\n\r"$`\\'):
    raise SystemExit("Переместите проект и Python в папку без специальных символов")
legacy = apps / "bee-kde.desktop"
target = apps / "nectar-macro.desktop"
argument = path.replace("%", "%%")
command = f'Exec="{python.replace("%", "%%")}" "{argument}"'
old_command = f'Exec=/usr/bin/python "{argument}"'
if target.is_symlink() or (target.exists() and not {command, old_command}.intersection(target.read_text().splitlines())):
    raise SystemExit("Ярлык Nectar Macro уже занят другим приложением")
target.write_text(f"""[Desktop Entry]
Type=Application
Name=Nectar Macro
{command}
Icon={root / 'bubble.png'}
Terminal=false
Categories=Utility;
""")
if legacy.is_file() and not legacy.is_symlink() and {command, old_command}.intersection(legacy.read_text().splitlines()):
    legacy.unlink()
print("В меню добавлен Nectar Macro. Не перемещайте папку проекта.")
