import subprocess
import cv2
import numpy as np


def capture(output, env=None):
    cmd = ["grim", "-t", "ppm"]
    if output:
        cmd += ["-o", output]
    data = subprocess.check_output(cmd + ["-"], timeout=3, env=env)
    frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise ValueError("Нет кадра grim")
    return frame


def crop(frame, rect):
    x, y, w, h = rect
    if min(x, y) < 0 or min(w, h) <= 0 or y+h > frame.shape[0] or x+w > frame.shape[1]:
        raise ValueError("Область вне кадра")
    return frame[y:y+h, x:x+w]


def fill(frame, cfg):
    # ROI содержит только внутренность шкалы. Учитываем и фон пустой части.
    hsv = cv2.cvtColor(crop(frame, cfg["bar"]), cv2.COLOR_BGR2HSV)
    def mask(ranges):
        result = np.zeros(hsv.shape[:2], np.uint8)
        for low, high in ranges:
            result |= cv2.inRange(hsv, tuple(low), tuple(high))
        return result > 0
    full, empty = mask(cfg["filled"]), mask(cfg["empty"])
    if (list(cfg["bar"]) == [700,25,219,6] and frame.shape[:2]==(1040,1280)
        and cfg["filled"]==[[[0,62,70],[179,255,255]]]
        and cfg["empty"]==[[[0,0,35],[179,61,185]]]):
        # The translucent, unfilled bar picks up the field's colour.
        # Check both strips outside the numbers, using brightness as well as HSV.
        def strip(pixels):
            colour=cv2.cvtColor(pixels,cv2.COLOR_BGR2HSV)
            hue,sat,val=cv2.split(colour)
            lit=(val>=165)&(sat>=62)&((hue<=88)|(hue>=165))
            # Amber/red fill darkens around two thirds full.
            lit |= (val>=120)&(sat>=95)&((hue<=48)|(hue>=170))
            dark=(val>=35)&(val<155)&(sat<125)&~lit
            return lit,dark
        full,empty=strip(crop(frame,cfg["bar"]))
        full2,empty2=strip(frame[49:53,700:919])
        if (full ^ empty).mean()<.72:
            if (full2 ^ empty2).mean()<.85:
                raise ValueError("Не удалось определить цвет шкалы")
            full,empty=full2,empty2
        elif (full2 ^ empty2).mean()>=.8:
            full=np.vstack((full,full2))
            empty=np.vstack((empty,empty2))
    if (full ^ empty).mean() < .72:
        raise ValueError("Шкала не распознана. Проверьте HSV и фокус")
    # Fit one left-to-right boundary. Ignore isolated coloured pixels.
    filled=full.mean(axis=0)
    blank=empty.mean(axis=0)
    costs=np.r_[0,np.cumsum(blank)]+np.r_[np.cumsum(filled[::-1])[::-1],0]
    edge=int(costs.argmin())
    if costs[edge] > .10*len(filled):
        raise ValueError("Не удалось определить границу заполнения рюкзака")
    return edge/len(filled)


def numeric_fill(shot,cfg):
    """Read only the fixed English HUD. Reject malformed or impossible counts."""
    if shot.shape[:2]!=(1040,1280) or list(cfg["bar"])!=[700,25,219,6]:
        return None
    import re
    from quests import ocr
    mask=cv2.inRange(shot[31:49,700:920],(165,)*3,(255,)*3)
    if not mask.any():
        return None
    try:
        text=ocr(cv2.resize(255-mask,None,fx=4,fy=4),7)
    except (OSError,subprocess.SubprocessError,UnicodeError):
        return None
    count=r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)"
    match=re.match(rf"^({count})/({count})(?=$|[ (])",text.strip())
    if not match:
        return None
    value,total=(int(n.replace(",","")) for n in match.groups())
    if 0<=value<=total and total>0:
        return value/total
    return None


class BarUnavailable(RuntimeError):
    pass


def read_fill(frame,cfg,io,report):
    # Hold no keys during retries. Never invent a percentage from a stale frame.
    for attempt in range(34):
        shot=frame()
        try:
            value=fill(shot,cfg)
        except ValueError as exc:
            if attempt in (1,5,12,22,32):
                ratio=numeric_fill(shot,cfg)
                if ratio is not None:
                    report("Шкала • заполнение по числам игры")
                    return shot,ratio
            if attempt==33:
                raise BarUnavailable(str(exc)) from exc
            if attempt==4:
                report("Не удалось прочитать рюкзак • повторяю замер")
            io.hold("",.25 if attempt<4 else 1)
        else:
            if attempt>=5:
                report("Шкала снова видна • продолжаю")
            return shot,value


def read_or_pause(frame,cfg,io,report):
    while True:
        try:
            return read_fill(frame,cfg,io,report)
        except BarUnavailable as exc:
            io.pause()
            report(f"Не удалось прочитать рюкзак • пауза. F1 для повторной проверки")
            io.wait()


def matches(frame, rect, template):
    area = crop(frame, rect)
    if any(a < b for a, b in zip(area.shape, template.shape)):
        raise ValueError("Шаблон больше зоны поиска")
    return cv2.matchTemplate(area, template, cv2.TM_CCOEFF_NORMED).max() >= .90


from pathlib import Path
HUD=np.load(Path(__file__).with_name("hud.npy"))


def check_game(f):
    if f.shape[:2]!=(1040,1280) or cv2.matchTemplate(
        cv2.cvtColor(f[19:63,630:699],cv2.COLOR_BGR2GRAY),HUD,cv2.TM_CCOEFF_NORMED).max()<.85:
        raise RuntimeError("Интерфейс Bee Swarm не виден. Ввод остановлен")
    return f
