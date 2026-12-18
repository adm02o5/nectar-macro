"""Проверки HUD для 1280×1040. Нумерация слева направо лицом к сотам."""
from pathlib import Path
import cv2
import numpy as np
import vision
import scene
from tasks.routes import route

ROOT=Path(__file__).resolve().parent
NAME="Pine Tree Forest"
def steps(line):
    return [["@"+s.split("/")[0],float(s.split("/")[1])] for s in line.split()]

RAMP=steps("W/.85 D/6.2 D+SPACE/.15 D/1.38 S/.4 D+SPACE/.15 D/.55 D/.35 W/.21 D/.35")
FLIGHT=steps("E/.1 S+D/.925 S+D+SPACE/.1 S+D/.12 S+D+SPACE/.1 S+D/4.15 SPACE/.1 /1 D/1.65")
BACK=steps("W/6 W+D/.46 W/3.5 W+A+SPACE/.15 W+A/.25 W+A+SPACE/.15 W+A/3.5 W+A/4 W+A+SPACE/.17 W+A/1.6 W+SPACE/.15 W/2.5 D/.53 W+SPACE/.18 W/3.6")
MARKS=np.load(ROOT/"signals.npz")


def hint(frame,name):
    if frame.shape[:2]!=(1040,1280):
        raise ValueError("Для Pine нужен дисплей 1280×1040")
    area=frame[58:155,420:860]
    if name=="stop":
        red=cv2.inRange(cv2.cvtColor(area,cv2.COLOR_BGR2HSV),(0,110,110),(16,255,255))
        return red.mean()>.20
    # Белые буквы остаются видимыми при разной прозрачности подсказки.
    mask=cv2.inRange(area,(218,218,218),(255,255,255))
    return cv2.matchTemplate(mask,MARKS[name],cv2.TM_CCOEFF_NORMED).max()>.74


def empty(frame):
    # Дробь «0/» позволяет отличить пустую сумку от малого количества пыльцы.
    mask=cv2.inRange(frame[32:52,700:723],(195,195,195),(255,255,255))
    return cv2.matchTemplate(mask,MARKS["zero"],cv2.TM_CCOEFF_NORMED)[0,0]>.82


def flowers(frame):
    hsv=cv2.cvtColor(frame[330:920],cv2.COLOR_BGR2HSV)
    blue=cv2.inRange(hsv,(105,114,115),(132,255,255))
    green=cv2.inRange(hsv,(36,60,55),(93,255,255))
    return sum((b>0).mean()>.035 and (g>0).mean()>.25
               for b,g in zip(np.array_split(blue,4,axis=1),np.array_split(green,4,axis=1)))>=2


def to_field(io,cfg,frame,report):
    first=cfg["route"]
    if first!=RAMP+FLIGHT:
        route(io,cfg,first)
        return
    cannon(io,cfg,frame,report)
    route(io,cfg,FLIGHT)
    io.hold("",.35)
    from navigation import visible
    landing=frame()
    kind,score=scene.predict(landing)
    if kind=="pine" and score>.85:
        report("Nectar AI • похоже на Pine Tree, проверяю цветы")
    if not flowers(landing) and not visible(landing,NAME):
        raise RuntimeError("После посадки не вижу синих цветов. Сбор остановлен")
    report("Вижу синие цветы • сбор")


def cannon(io,cfg,frame,report):
    for attempt in range(2):
        if attempt:
            if not empty(frame()):break
            report("Повторный заход к пушке")
            route(io,cfg,cfg["reset"])
            io.hold("",1)
            if not hint(frame(),"idle"):break
        if approach(io,cfg,frame,report):
            report("Пушка найдена • полёт")
            return
    raise RuntimeError("Не вижу Fire the Red Cannon. Выстрел отменён")


def approach(io,cfg,frame,report):
    ramp=[s[:] for s in RAMP]
    ramp[1][1]=max(1.6,6.2-(int(cfg["hive"])-2)*1.13)
    report("Улей "+str(cfg["hive"])+" → Red Cannon")
    for i,step in enumerate(ramp):
        route(io,cfg,[step])
        if i>=6:
            io.hold("",.22)
            if hint(frame(),"fire"):
                break
    else:
        for keys,sec in [("W",.18),("D",.23),("A",.39),("S",.22),("D",.24)]:
            io.hold(keys,sec)
            io.hold("",.25)
            if hint(frame(),"fire"):
                break
        else:
            return False
    return True


def near_fence(shot):
    # The white fence by the red base spans the middle of the screen.
    region=shot[184:540,100:-100]
    grey=(np.ptp(region,axis=2)<10)&(region[:,:,1]>120)&(region[:,:,1]<205)
    return grey.mean()>.40 and (grey.mean(axis=1)>.72).sum()>12


def stalled(before, after):
    # Compare scenery on both sides, ignoring the player, bees near the
    # centre, chat, counters and the item bar.
    def sides(f):
        roi = np.hstack((f[235:830,110:475], f[235:830,805:1170]))
        return cv2.resize(roi,(80,64),interpolation=cv2.INTER_AREA)
    diff = cv2.absdiff(sides(before),sides(after))
    return (diff.max(axis=2) < 14).mean() > .78


def home(io,cfg,frame,report):
    report("Пешком к ульям")
    path = cfg.get("return_to_hive") or BACK
    # Preserve jump and glider timings. Scale only the long walks at
    # the start and end of the original Pine return.
    if path == BACK:
        path = [step[:] for step in path]
        for i in (0, 2, 14):
            path[i][0] = path[i][0].lstrip("@")
        route(io,cfg,path[:2])
        shot=frame()
        kind,score=scene.predict(shot)
        b,g,r=cv2.split(shot[220:820,120:1160].astype(float))
        green=((g>r*1.35)&(g>b)&(g<120)).mean()
        dark=(g<65).mean()
        likely_tree=kind=="tree" and score>.95 and green>.40 and dark>.28
        if likely_tree or (green>.44 and dark>.32):
            report("Дерево перекрыло путь • обхожу справа")
            io.hold("D",.75)
            io.hold("W",.6)
            io.hold("A",.28)
        route(io,cfg,path[2:-1])
        approach_pads(io,cfg,frame,report)
    else:
        route(io,cfg,path)
        io.hold("S",.39)
    search(io,cfg,frame,report)


def approach_pads(io,cfg,frame,report):
    from pads import row
    scale=cfg["base_speed"]/cfg["speed"]
    io.hold("W",.86*scale)
    io.hold("",.45)
    seen=False
    for _ in range(26):
        shot=frame()
        if hint(shot,"honey") or hint(shot,"idle"):
            return
        y=row(shot)
        kind,score=scene.predict(shot)
        if kind=="road" and score>.85:
            if y is not None:report("Nectar AI • площадка на дороге, продолжаю к ульям")
            y=None
        if kind=="hive" and score>.90 and y is not None and 535<=y<=730:
            report("Nectar AI • ряд ульев и площадка подтверждены")
            return
        report("Подход к площадкам")
        if y is not None and 535 <= y <= 750:
            report("Вижу площадки • останавливаю движение вперёд")
            return
        if y is not None and y>760:
            io.hold("S",.20*scale)
        elif seen and (y is None or y<300):
            io.hold("S",.18*scale)
            return
        else:
            seen=seen or (y is not None and y>435)
            io.hold("W",.18*scale)
        io.hold("",.22)
    report("Ищу площадки при отходе от стены")
    for _ in range(7):
        io.hold("S",.18*scale)
        io.hold("",.22)
        shot=frame()
        y=row(shot)
        kind,score=scene.predict(shot)
        if hint(shot,"honey") or hint(shot,"idle") or (y is not None and 465<y<740 and not (kind=="road" and score>.85)):
            return
    raise RuntimeError("Не вижу ряд площадок. Сохраняю пыльцу")


def search(io,cfg,frame,report):
    report("Ищу свой улей вдоль ряда")
    crossed=False
    recovered = False
    for key,count in [("A",20),("D",24)]:
        previous = None
        blocked = 0
        for i in range(count):
            io.hold("",.33)
            shot=frame()
            if hint(shot,"honey") or hint(shot,"idle"):
                io.hold("",.24)
                check=frame()
                if hint(check,"honey") or hint(check,"idle"):
                    return
            if (not crossed and cfg.get("return_to_hive")==BACK and key=="A"
                    and near_fence(shot)):
                report("Вижу ограду возле красной базы • переход к ульям")
                crossed=True
                previous = None
                blocked = 0
                route(io,cfg,steps("A/.36 W+SPACE/.15 W/1.45 W+SPACE/.15 W/1.7 W+SPACE/.15 W/2.65 S/.80"))
                continue
            from pads import row
            y=row(shot)
            if y is not None and 315<y<490 and i%2==0:
                io.hold("W",.23)
                previous=None
            elif y is not None and y>760 and i%2==0:
                io.hold("S",.18)
                previous=None
            if previous is not None and stalled(previous, shot):
                blocked += 1
            else:
                blocked = 0
            if blocked >= 2:
                if recovered:
                    raise RuntimeError("Нет движения после обхода. Остановка без Reset")
                report("Нет движения у ульев • отхожу от стены")
                recovered = True
                previous = None
                blocked = 0
                io.hold("S", .32)
                io.hold(key + " SPACE", .15)
                continue
            previous = shot
            io.hold(key,.36)
    sweep_back(io,cfg,frame,report)


def sweep_back(io,cfg,frame,report):
    # The right-hand ramp can pin the player behind the white discs.
    # Return one lane closer to the camera and recheck every short step.
    from pads import row
    report("Улей не найден • проверяю площадки справа налево")
    for _ in range(3):
        shot=frame()
        if hint(shot,"honey") or hint(shot,"idle"):
            return
        y=row(shot)
        if y is not None and y<685:
            break
        io.hold("S",.21)
        io.hold("",.20)
    for i in range(65):
        if i==31:
            report("Повторная проверка от левого края")
            io.hold("S",.22)
            io.hold("",.25)
        shot=frame()
        if hint(shot,"honey") or hint(shot,"idle"):
            io.hold("",.22)
            shot=frame()
            if hint(shot,"honey") or hint(shot,"idle"):
                report("Свой улей подтверждён")
                return
        y=row(shot)
        if i%3==0 and y is not None:
            if y>710:io.hold("S",.17)
            elif 330<y<475:io.hold("W",.17)
        io.hold("A" if i<31 else "D",.26)
        io.hold("",.28)
    raise RuntimeError("Не вижу свой улей. Конвертация отменена")


def at_hive(io,frame):
    """Late pollen from a companion can arrive immediately after respawn."""
    for _ in range(35):
        shot=frame()
        if hint(shot,"idle"):return True
        if hint(shot,"honey"):
            io.hold("E",.12)
            io.hold("",1.4)
        else:
            io.hold("",.45)
    return False
