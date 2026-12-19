"""Report failures before the main Tk window exists."""
import ctypes
from pathlib import Path
import tempfile
import traceback
import sys


def main():
    try:
        import app
        app.run()
    except Exception as exc:
        message=f"{type(exc).__name__}: {exc}"
        try:
            path=Path(tempfile.gettempdir())/"NectarMacro-startup.log"
            path.write_text(traceback.format_exc(),encoding="utf-8")
            message+=f"\n\nЖурнал запуска\n{path}"
        except OSError:
            pass
        if "--self-test" in sys.argv:
            raise
        ctypes.windll.user32.MessageBoxW(None,message,"Nectar Macro • Ошибка запуска",16)
        sys.exit(1)


if __name__=="__main__":
    main()
