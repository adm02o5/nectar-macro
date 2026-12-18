"""Ярлык запускает приложение из текущей папки без копирования настроек."""
import os
from pathlib import Path

root = Path(__file__).resolve().parent
apps = Path(os.environ.get("XDG_DATA_HOME") or Path.home()/".local/share") / "applications"
apps.mkdir(parents=True, exist_ok=True)
path = str(root / "app.py")
if any(c in path for c in '\n\r"$`\\'):
    raise SystemExit("Переместите проект в папку без специальных символов")
legacy = apps / "bee-kde.desktop"
target = apps / "nectar-macro.desktop"
command = f'Exec=/usr/bin/python "{path.replace("%", "%%")}"'
if target.is_symlink() or (target.exists() and command not in target.read_text().splitlines()):
    raise SystemExit("Ярлык Nectar Macro уже занят другим приложением")
target.write_text(f"""[Desktop Entry]
Type=Application
Name=Nectar Macro
{command}
Icon={root / 'bubble.png'}
Terminal=false
Categories=Utility;
""")
if legacy.is_file() and command in legacy.read_text().splitlines():
    legacy.unlink()
print("В меню добавлен Nectar Macro. Не перемещайте папку проекта.")
