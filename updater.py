"""Windows launcher. Use only assets published for this repository on GitHub."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import urllib.request

VERSION = "1.0.1"
DATA = Path(os.environ["LOCALAPPDATA"]) / "NectarMacro"
DATA.mkdir(exist_ok=True)
API = "https://api.github.com/repos/adm02o5/nectar-macro/releases/latest"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def number(tag):
    if not re.fullmatch(r"v?\d+\.\d+\.\d+", tag):
        raise ValueError(tag)
    return tuple(map(int, tag.lstrip("v").split(".")))


def launch():
    if not getattr(sys, "frozen", False) or (DATA / ".no-update").exists():
        return "Обновление отключено"
    cache = DATA / "updates"
    cache.mkdir(exist_ok=True)
    status = "Нет связи с GitHub • локальная версия"
    try:
        with urllib.request.urlopen(API, timeout=4) as response:
            release = json.load(response)
        tag = release["tag_name"]
        status = "Установлена актуальная версия"
        if number(tag) > number(VERSION):
            asset = next(a for a in release["assets"] if a["name"] == "NectarMacro.exe")
            sha = asset["digest"].removeprefix("sha256:")
            if not re.fullmatch("[a-f0-9]{64}", sha):
                raise ValueError("Invalid SHA256")
            dest = cache / (tag + ".exe")
            if not dest.exists() or digest(dest) != sha:
                url = f"https://github.com/adm02o5/nectar-macro/releases/download/{tag}/NectarMacro.exe"
                with tempfile.TemporaryDirectory(dir=cache) as tmp:
                    part = Path(tmp) / "download"
                    with urllib.request.urlopen(url, timeout=20) as src, part.open("wb") as out:
                        while block := src.read(1048576):
                            out.write(block)
                            if out.tell() > 250_000_000:
                                raise ValueError("Oversized download")
                    if digest(part) != sha:
                        raise ValueError("Checksum mismatch")
                    part.replace(dest)
            marker = cache / (tag + ".sha256")
            marker.write_text(sha)
    except Exception:
        status = "Обновление недоступно • локальная версия"
    for marker in sorted(cache.glob("v*.*.*.sha256"), reverse=True,
                         key=lambda p: tuple(int(n) for n in re.findall(r"\d+",p.stem))):
        try:
            if number(marker.stem) <= number(VERSION):
                continue
            exe = marker.with_suffix(".exe")
            if digest(exe) == marker.read_text():
                subprocess.Popen([str(exe), "--cached"], cwd=DATA,
                                 env={**os.environ,"PYINSTALLER_RESET_ENVIRONMENT":"1"})
                sys.exit(0)
        except (OSError,ValueError):
            continue
    return status
