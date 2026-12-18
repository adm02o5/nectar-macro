"""Install fast-forward updates before importing the application."""
from pathlib import Path
import fcntl
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
URL = "https://github.com/adm02o5/nectar-macro.git"


def git(*args):
    return subprocess.check_output(
        ["git", *args], cwd=ROOT, timeout=12, text=True,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        stderr=subprocess.DEVNULL).strip()


def update():
    if not (ROOT / ".git").is_dir() or (ROOT / ".no-update").exists():
        return "Автообновление отключено"
    try:
        if git("branch", "--show-current") != "main" or git("status", "--porcelain", "-uno"):
            return "Обновление пропущено • другая ветка или локальные изменения"
        old = git("rev-parse", "HEAD")
        git("fetch", "--no-tags", "--no-recurse-submodules", URL, "refs/heads/main")
        new = git("rev-parse", "FETCH_HEAD")
        if new == old:
            return f"Версия {old[:7]} • актуальна"
        git("merge-base", "--is-ancestor", old, new)
        git("merge", "--ff-only", "--no-overwrite-ignore", new)
        return f"Обновлено до {new[:7]}"
    except (OSError, subprocess.SubprocessError):
        return "Обновление недоступно • запускаю локальную версию"


def launch():
    # Keep a shared lock while this copy runs. Never update during a second launch.
    with (ROOT / ".update.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            fcntl.flock(lock, fcntl.LOCK_SH)
            status = "Обновление пропущено • открыто другое окно"
        else:
            status = update()
            fcntl.flock(lock, fcntl.LOCK_SH)
        os.set_inheritable(lock.fileno(), True)
        os.execv(sys.executable, [sys.executable, str(ROOT / "app.py"), "--updated", status])
