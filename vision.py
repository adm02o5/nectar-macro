import subprocess
from itertools import chain
import cv2
import numpy as np


def capture(output, env=None):
    return env.capture()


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


HONEY_LABEL=np.load(Path(__file__).with_name("labels.npz"))["honey"]
_cached=None

# Capture normalizes the client to 1280×1040 before detection. At the two
# supported extremes, one-pixel-native UI text falls outside the old grid.
# Test coupled width/height hypotheses, not a larger Cartesian search space.
_CLIENT_SCALES = tuple((1280/w,1040/h) for w,h in
                       ((3840,2160),(2560,1440),(1920,1080),(1600,900),
                        (1366,768),(1280,720),(1024,768),(800,600),(640,480),
                        (640,520)))


def _match(gray, label, sx, sy, left, right, top=0, bottom=155):
    template=cv2.resize(label,None,fx=sx,fy=sy,interpolation=cv2.INTER_AREA)
    part=gray[top:bottom,left:right]
    if min(np.subtract(part.shape,template.shape))<0:
        return 0,0,0
    _,score,_,(x,y)=cv2.minMaxLoc(cv2.matchTemplate(part,template,cv2.TM_CCOEFF_NORMED))
    h,w=template.shape
    return score,left+x+w/2,top+y+h/2


def _anchors(gray,sx,sy):
    # The two labels are 300 reference pixels apart, on the same baseline.
    p,x,y=_match(gray,HUD,sx,sy,575,805)
    if p<.68:
        return
    expected=round(x-300*sx)
    h,u,v=_match(gray,HONEY_LABEL,sx,sy,max(0,expected-64),expected+64,
                 max(0,int(y)-25),int(y)+26)
    if h>=.62 and abs(y-v)<=3 and abs(x-u-300*sx)<20:
        return p+h,(x-u)/300,sy,x,y


def check_game(f):
    global _cached
    if f.shape[:2]!=(1040,1280):
        raise RuntimeError("Неверный размер кадра Roblox")
    gray=cv2.cvtColor(f[:155],cv2.COLOR_BGR2GRAY)
    p,x,y=_match(gray,HUD,1.,1.,630,699,19,63)
    if p>=.85 and abs(x-669)<=1 and abs(y-40.5)<=1:
        # Even the fast path must prove BOTH labels; a Pollen-shaped icon alone
        # is not permission to move. Restrict Honey to its known position.
        h,u,v=_match(gray,HONEY_LABEL,1.,1.,337,401,19,63)
        if h>=.62 and abs(x-u-300)<=2 and abs(y-v)<=2:
            return f
    if gray.max()==gray.min():
        raise RuntimeError("Верх кадра Roblox однотонный: меток Honey и Pollen не видно")
    match=_anchors(gray,*_cached) if _cached else None
    if not match:
        grid=((sx,sy) for sx in (.28,.32,.37,.4,.45,.5,.6,.7,.8,.9,1.,1.1,1.2,1.3,1.4,1.5,1.6,1.7,1.8)
                    for sy in (.54,.65,.72,.8,.9,1.,1.1,1.2,1.35,1.5,1.65,1.8))
        candidates=(_anchors(gray,sx,sy) for sx,sy in chain(_CLIENT_SCALES,grid))
        match=max(filter(None,candidates),default=None)
    if not match:
        raise RuntimeError("Не вижу Honey и Pollen. Проверьте язык и масштаб окна Roblox")
    _,sx,sy,x,y=match
    _cached=sx,sy
    # Correct only the overlay. Keep world coordinates for pathing and input.
    matrix=np.float32([[sx,0,x-669*sx],[0,sy,y-40.5*sy]])
    out=f.copy()
    out[:155]=cv2.warpAffine(f,matrix,(1280,155),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP)
    return out
