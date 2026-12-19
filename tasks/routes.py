from itertools import count
import time

PATTERNS = {
    "Snake": "W D S D W D S A A A",
    "Diamond": "W+D S+D S+A W+A",
    "Cross": "W S S W A D D A",
    "Line": "D A A D",
    "Stationary": "-",
    "Spiral": "W D S S A A W W D S",

    "Squares": "W D S A",
    "CornerXSnake": "W+D A S+D A W+A D S+A D",
    "E_lol": "W W D A S D A S D A",
}


def route(io, cfg, steps):
    for keys, duration in steps:
        # Только наземные шаги масштабируются. @ — фиксированное время.
        fixed = keys.startswith("@")
        io.hold(keys.lstrip("@").replace("+", " "),
                duration if fixed else duration * cfg["base_speed"] / cfg["speed"])


def movement(io,cfg,keys):
    if cfg.get("mirror"):
        keys=keys.translate(str.maketrans("AD","DA"))
    width=cfg.get("width",1) if keys in ("D","A") else 1
    io.hold(keys.replace("+"," ").replace("-",""),cfg["step"]*width*cfg["base_speed"]/cfg["speed"],click=True)


def gather(io, cfg, read, interrupt=lambda:False, assist=None):
    start=time.monotonic()
    rounds = cfg["max_rounds"]
    minutes = cfg.get("minutes", 15)
    for lap in (count() if rounds == 0 else range(rounds)):
        for keys in PATTERNS[cfg["pattern"]].split():
            if read() >= cfg["full"]:
                io.hold("", .2)
                if read() >= cfg["full"]:
                    return "Порог заполнения"
            if interrupt():
                return "Задача в очереди"
            if minutes and time.monotonic()-start >= minutes*60:
                return "Лимит времени"
            if assist:
                assist(lap,keys)
            movement(io,cfg,keys)
    return "Лимит кругов"
