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
            dark=(val>=35)&(val<155)&(sat<125)
            return lit,dark
        full,empty=strip(crop(frame,cfg["bar"]))
        if (full ^ empty).mean()<.72:
            raise ValueError("Шкала закрыта или изображение ещё загружается")
        full2,empty2=strip(frame[49:53,700:919])
        if (full2 ^ empty2).mean()>=.8:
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


def read_fill(frame,cfg,io,report):
    for attempt in range(5):
        shot=frame()
        try:
            return shot,fill(shot,cfg)
        except ValueError as exc:
            if attempt==4:
                raise RuntimeError(f"Рюкзак • {exc}. Сбор остановлен после 5 проверок") from exc
            if not attempt:
                report("Шкала не видна • повторяю замер")
            io.hold("",.25)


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
