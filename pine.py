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
    for threshold in (195,175):
        mask=cv2.inRange(frame[29:55,698:725],(threshold,)*3,(255,)*3)
        if cv2.matchTemplate(mask,MARKS["zero"],cv2.TM_CCOEFF_NORMED).max()>.82:
            return True
    return False


def require_empty(io,frame):
    """A missing HUD and a partially filled backpack both forbid Reset."""
    for index in range(3):
        if index:
            io.hold("",.25)
        if not empty(frame()):
            raise RuntimeError("Пустой рюкзак не подтверждён. Reset отменён")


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
    probe = cfg.get("_landing_probe")
    if probe is not None:
        probe.before_flight(cfg.get("hive"))
    route(io,cfg,FLIGHT)
    io.hold("",.35)
    from navigation import visible
    landing=frame()
    kind,score=scene.predict(landing)
    if kind=="pine" and score>.85:
        report("Nectar AI • похоже на Pine Tree, проверяю цветы")
    has_flowers = flowers(landing)
    accepted = has_flowers or visible(landing,NAME)
    if probe is not None:
        probe.landing(landing, (kind,score), has_flowers, bool(accepted))
    if not accepted:
        raise RuntimeError("После посадки не вижу синих цветов. Сбор остановлен")
    report("Вижу синие цветы • сбор")


def cannon(io,cfg,frame,report):
    for attempt in range(2):
        if attempt:
            require_empty(io,frame)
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


def approach_pads(io,cfg,frame,report,allow_detour=True):
    from pads import row,distant_row
    scale=cfg["base_speed"]/cfg["speed"]
    io.hold("W",.86*scale)
    io.hold("",.45)
    seen=False
    retreated=False
    for _ in range(26):
        shot=frame()
        if hint(shot,"honey") or hint(shot,"idle"):
            return
        if hive_gap(shot):
            if retreat_gap(io,frame,report):
                return
            retreated=True
            break
        if distant_row(shot):
            report("Вижу дальний ряд • подхожу к ульям")
            io.hold("W",.38*scale)
            io.hold("",.25)
            seen=False
            continue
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
    if not retreated:
        report("Ищу площадки при отходе от стены")
    for _ in range(0 if retreated else 7):
        io.hold("S",.18*scale)
        io.hold("",.22)
        shot=frame()
        y=row(shot)
        kind,score=scene.predict(shot)
        if hint(shot,"honey") or hint(shot,"idle") or (y is not None and 465<y<740 and not (kind=="road" and score>.85)):
            return
    # Keep a confirmed landmark even if a companion covers the last frame.
    landmarks={}
    all_detectors=(("blue_end",blue_end),("field_fence",field_fence),("red_field",red_field),
                   ("red_shop",red_shop),("right_platform",right_platform))
    detectors=all_detectors if allow_detour else all_detectors[:1]
    samples=[]
    for index in range(1,4):
        io.hold("",.30)
        shot=frame()
        if hint(shot,"honey") or hint(shot,"idle"):
            return
        y=row(shot)
        kind,score=scene.predict(shot)
        if y is not None and 465<y<740 and not (kind=="road" and score>.85):
            return
        samples.append((shot,kind,score,y))
        for name,detect in detectors:
            if detect(shot):
                landmarks.setdefault(name,[]).append((index,shot))
                break
        if distant_row(shot) and allow_detour:
            report("Вижу дальний ряд после отхода • повторяю подход")
            return approach_pads(io,cfg,frame,report,False)
    selected, consensus = len(samples), "последний кадр"
    for label,frames in landmarks.items():
        if len(frames)>=2:
            selected,shot=frames[-1]
            consensus=f"{label}:{len(frames)}/3"
            break
    budget = "обход доступен" if allow_detour else "обход исчерпан"
    eligible = ",".join(name for name,_ in detectors)
    observed = []
    decision = "без подтверждённого обхода"
    for index,(sample,sample_kind,sample_score,sample_y) in enumerate(samples,1):
        hits = [name for name,detect in all_detectors if detect(sample)]
        pad = str(round(sample_y)) if sample_y is not None else "нет"
        observed.append(f"{index}:{sample_kind}:{sample_score:.0%}:{pad}:{','.join(hits) or 'нет'}")
        if index == selected:
            decision = next((name for name,_ in detectors if name in hits), decision)
    report(f"Ищу ориентиры • {budget}, допустимы: {eligible}, кадры: {'; '.join(observed)}"
           f" • выбран кадр {selected} ({consensus}), кандидат: {decision}")
    # A spent detour plus failed gap retreat can leave two consistent distant
    # pads followed by a road veto. Distant pads permit only passive rechecks,
    # never an approach, another detour, or overriding the latest road veto.
    if (not allow_detour and retreated and not landmarks and
            recapture_spent_gap_row(frame,samples)):
        report("Площадки повторно подтверждены без движения • продолжаю поиск")
        return
    if allow_detour and not landmarks:
        from red_ledge import confirmed_side
        if confirmed_side([sample[0] for sample in samples]):
            report("Красная база • подтверждён боковой край выступа [red_ledge]")
            return bypass_shop(io,cfg,frame,report)
    return detour(io,cfg,frame,report,shot,allow_detour)


def recapture_spent_gap_row(frame,samples):
    from pads import matching_pose, near_pose, row, same_distant_pair
    if len(samples)!=3:
        return False
    previous=[s[0] for s in samples]
    # Captures must be separate reads, with two non-vetoed distant views and a
    # fresh terminal contradiction before spending the remaining two reads.
    road=lambda kind,score: kind=="road" and score>.85
    if (len({id(f) for f in previous})!=3 or
            any(road(s[1],s[2]) for s in samples[:2]) or
            not road(samples[2][1],samples[2][2]) or
            not same_distant_pair(*previous[:2])):
        return False
    old_y=None
    old_pose=[]
    for _ in range(2):
        current=frame()
        if any(current is earlier for earlier in previous):
            return False
        previous.append(current)
        y=row(current)
        kind,score=scene.predict(current)
        if y is None or not 465<y<740 or road(kind,score):
            return False
        pose=near_pose(current,y)
        if not pose:
            return False
        if old_y is not None and (abs(y-old_y)>9 or
                not any(matching_pose(a,b) for a in old_pose for b in pose)):
            return False
        old_y,old_pose=y,pose
    return True


def detour(io,cfg,frame,report,shot,allow_detour=True):
    if blue_end(shot):
        report("Ищу выход • Крайний синий улей слева • выхожу к ряду [blue_end]")
        io.hold("S",.63)
        return
    if allow_detour and field_fence(shot):
        report("Ищу выход • Вижу белую ограду на поле • перехожу к ульям [field_fence]")
        route(io,cfg,steps("D/.47 W/.57 W+SPACE/.15 W/1.1 W+SPACE/.15 W/.78"))
        io.hold("",.35)
        check=frame()
        if hint(check,"idle") or hint(check,"honey"):
            return
        return approach_pads(io,cfg,frame,report,False)
    if allow_detour and red_field(shot):
        report("Ищу выход • Красное поле у стены • иду влево к ульям [red_field]")
        route(io,cfg,steps("A+SPACE/.15 A/2.1 A+SPACE/.15 A/2.0"))
        io.hold("",.4)
        shot=frame()
        if meadow(shot):
            cross_meadow(io,cfg,report)
        if not red_shop(shot) and not right_platform(shot):
            return approach_pads(io,cfg,frame,report,False)
    if allow_detour and red_shop(shot):
        report("Ищу выход • Красная постройка • обхожу слева к ульям [red_shop]")
        return bypass_shop(io,cfg,frame,report)
    if allow_detour and right_platform(shot):
        report("Ищу выход • Жёлтая площадка справа • обхожу ограду [right_platform]")
        io.hold("A",2.1)
        io.hold("",.25)
        if not fence_visible(frame()):
            raise RuntimeError("Ограда не подтверждена. Сохраняю пыльцу")
        io.hold("A",1.7)
        io.hold("",.25)
        if not fence_visible(frame()):
            raise RuntimeError("Потерял ограду. Сохраняю пыльцу")
        for _ in range(3):
            io.hold("W SPACE",.15)
            io.hold("W",1.55)
            f=frame()
            if hint(f,"honey") or hint(f,"idle"):
                return
        return approach_pads(io,cfg,frame,report,False)
    raise RuntimeError("Не вижу ряд площадок. Сохраняю пыльцу")


def bypass_shop(io,cfg,frame,report):
    # Reuse the existing left passage. Never spend the detour twice.
    route(io,cfg,steps("A+SPACE/.15 A/2.5 W+SPACE/.15 W/1.1"))
    return approach_pads(io,cfg,frame,report,False)


def blue_end(shot):
    hsv=cv2.cvtColor(shot,cv2.COLOR_BGR2HSV)
    blue=cv2.inRange(hsv[120:610,:600],(102,110,110),(133,255,255))
    wood=cv2.inRange(hsv[320:900,850:],(6,38,50),(23,220,245))
    gold=cv2.inRange(hsv[120:610,:220],(8,110,160),(37,255,255))
    return blue.mean()>60 and wood.mean()>58 and gold.mean()>12


def meadow(shot):
    floor=cv2.cvtColor(shot[400:910],cv2.COLOR_BGR2HSV)
    green=cv2.inRange(floor,(38,65,58),(90,255,255))
    h,s,v=cv2.split(floor)
    dots=(((h<9)|(h>170)|((h>102)&(h<130)))&(s>110)&(v>115))
    wall=cv2.cvtColor(shot[200:870,850:],cv2.COLOR_BGR2HSV)
    if cv2.inRange(wall,(17,125,94),(34,255,255)).mean()>215 and green[:,:480].mean()>85:
        return True
    white=cv2.inRange(floor,(0,0,180),(179,50,255))
    flowers=sum(1 for c in cv2.findContours(white,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0] if 140<cv2.contourArea(c)<4200 and cv2.boundingRect(c)[2]>21)
    return green.mean()>86 and dots.mean()>.018 and flowers>=10


def red_field(shot):
    hsv=cv2.cvtColor(shot,cv2.COLOR_BGR2HSV)
    def red(area):
        h,s,v=cv2.split(area)
        return (((h<9)|(h>170))&(s>125)&(v>45)).mean()
    floor=hsv[580:900]
    green=cv2.inRange(floor,(36,70,65),(90,255,255))
    return red(hsv[85:350,700:])>.48 and red(floor)>.045 and green.mean()>51


def red_shop(shot):
    # Red wall above the player, yellow floor on the left and a grey gate.
    hsv=cv2.cvtColor(shot,cv2.COLOR_BGR2HSV)
    h,s,v=cv2.split(hsv[95:435,400:830])
    red=((h<8)|(h>172))&(s>130)&(v>55)
    floor=cv2.inRange(hsv[390:610,:365],(16,105,135),(36,255,255))
    gate=cv2.inRange(hsv[80:580,890:1240],(0,0,65),(180,38,235))
    wall=cv2.inRange(hsv[90:610,975:],(170,120,65),(180,255,255))
    sign=cv2.inRange(hsv[160:325,490:650],(0,125,55),(9,255,255))
    # From the side the sign disappears. The wall is above a grey ledge
    # and the yellow floor extends to the bottom left of the frame.
    h,s,v=cv2.split(hsv[90:365,995:])
    side=((h<9)|(h>170))&(s>120)&(v>55)
    ledge=cv2.inRange(hsv[550:840,1080:],(0,0,65),(180,50,235))
    yellow=cv2.inRange(hsv[660:925,:390],(16,105,135),(36,255,255))
    if side.mean()>.55 and ledge.mean()>105 and yellow.mean()>97:
        return True
    return floor.mean()>32 and ((red.mean()>.20 and gate.mean()>45)
                                or (wall.mean()>135 and sign.mean()>50))


def right_platform(shot):
    # Yellow floor to the right of the flower field, with grass to the left.
    hsv=cv2.cvtColor(shot,cv2.COLOR_BGR2HSV)
    yellow=cv2.inRange(hsv[710:910,740:1240],(16,100,140),(36,255,255))
    grass=cv2.inRange(hsv[580:910,:380],(35,55,40),(92,255,255))
    return yellow.mean()>90 and grass.mean()>50 and scene.predict(shot)[0]!="hive"


def field_fence(shot):
    # Look for several separate vertical pickets above a green field.
    strip=shot[164:370,460:1220]
    grey=(np.ptp(strip,axis=2)<19)&(strip[:,:,1]>108)
    posts=grey.mean(axis=0)>.69
    borders=np.flatnonzero(np.diff(np.r_[False,posts,False]))
    widths=borders[1::2]-borders[::2]
    grass=cv2.inRange(cv2.cvtColor(shot[385:905],cv2.COLOR_BGR2HSV),
                      (35,60,55),(93,255,255))
    return (np.count_nonzero((widths>=15)&(widths<=95))>=3
            and grey.mean(axis=1).max()>.55 and grass.mean()>48)


def fence_visible(shot):
    area=shot[180:630,:1050]
    white=(np.ptp(area,axis=2)<18)&(area[:,:,1]>120)
    return white.mean()>.08 and (white.mean(axis=0)>.32).sum()>35


def leaderboard(shot):
    area=cv2.cvtColor(shot[165:745,70:1090],cv2.COLOR_BGR2HSV)
    return cv2.inRange(area,(4,110,15),(23,255,140)).mean()>155


def right_wall(shot):
    hsv=cv2.cvtColor(shot,cv2.COLOR_BGR2HSV)
    wall=cv2.inRange(hsv[180:800,800:],(0,0,20),(180,70,95))
    grass=cv2.inRange(hsv[370:830,:315],(38,70,65),(90,255,255))
    blue=cv2.inRange(hsv[100:355,:340],(100,110,110),(135,255,255))
    return wall.mean()>200 and grass.mean()>60 and blue.mean()>10


def cross_meadow(io,cfg,report):
    report("Цветы перед ульями • перехожу через ограду")
    route(io,cfg,steps("W+SPACE/.15 W/1.35 W+SPACE/.15 W/1.4 W+SPACE/.15 W/.9"))


def hive_gap(shot):
    # At close range the gold hive walls flank a dark vertical recess.
    hsv=cv2.cvtColor(shot[165:565],cv2.COLOR_BGR2HSV)
    gold=cv2.inRange(hsv,(12,110,85),(37,255,255))
    dark=hsv[:,:,2]<75
    return (gold[:,:480].mean()>75 and (gold[:,920:].mean()>55 or gold[:,:480].mean()>155)
            and dark[:250,500:900].mean()>.30)


def retreat_gap(io,frame,report):
    from pads import row
    report("Между ульями • отхожу до появления площадок")
    for _ in range(7):
        io.hold("S",.19)
        io.hold("",.25)
        shot=frame()
        if hint(shot,"honey") or hint(shot,"idle"):
            return True
        y=row(shot)
        if hive_gap(shot):
            # An accessory and a clipped pad can average to a plausible
            # midpoint even while both discs are still below the avatar.
            from pads import lane_height
            y=lane_height(shot)
        if y is not None and 460<y<720:
            report("Площадки видны • продолжаю поиск")
            return True
    return False


def retreat_slab(io,frame,report):
    from pads import facing_row, row
    report("Край жёлтой плиты • отхожу к видимому ряду")
    for _ in range(6):
        io.hold("S",.18)
        io.hold("",.24)
        shot=frame()
        if hint(shot,"honey") or hint(shot,"idle"):
            return
        y=row(shot)
        if y is not None and 460<y<715 and facing_row(shot):
            io.hold("",.24)
            check=frame()
            y2=row(check)
            if y2 is not None and abs(y-y2)<25 and facing_row(check):
                report("Проход вдоль площадок подтверждён")
                return
    raise RuntimeError("После отхода от плиты нет подтверждения прохода. Остановка без Reset")


def search(io,cfg,frame,report):
    from pads import facing_row,slab_edge,lane_height,club_pad
    report("Ищу свой улей вдоль ряда")
    crossed=False
    recovered = False
    recovered_direction = None
    board_passed = False
    gap_passed = False
    repeat_gap = False
    lane_reached = False
    club_seen = False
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
            # The CLUB dispenser is past hive 1. Its green letters and bees
            # looked like flowers, sending the meadow detour into a wall.
            if key=="A" and club_pad(shot):
                io.hold("",.24)
                confirm=frame()
                if hint(confirm,"honey") or hint(confirm,"idle"):
                    return
                if club_pad(confirm):
                    report("CLUB • левый край ряда, проверяю площадки вправо")
                    club_seen=True
                    break
            if key=="D" and club_seen and club_pad(shot):
                if i>=5:
                    raise RuntimeError("Не удалось покинуть площадку CLUB. Остановка без Reset")
                io.hold("D",.36)
                continue
            if not gap_passed and hive_gap(shot):
                gap_passed=True
                lane_reached=retreat_gap(io,frame,report)
                previous=None
                blocked=0
                continue
            if not crossed and meadow(shot) and scene.predict(shot)[0]!="hive" and not facing_row(shot):
                # A side view of grass and airborne bees beside the pads can
                # resemble the meadow. A second crossing needs a fence.
                if (club_seen or (lane_reached and cfg.get("return_to_hive")!=BACK)) and not field_fence(shot):
                    report("У ряда нет ограды • продолжаю проверку площадок")
                else:
                    crossed=True
                    if cv2.mean(shot[200:870,850:])[0]<55:
                        io.hold("A",1.25)
                    cross_meadow(io,cfg,report)
                    approach_pads(io,cfg,frame,report,False)
                    previous=None
                    blocked=0
                    continue
            if not board_passed and leaderboard(shot):
                board_passed=True
                report("Обхожу деревянное табло слева")
                route(io,cfg,steps("S/.92 A+SPACE/.15 A/1.65 W+SPACE/.15 W/1.25"))
                approach_pads(io,cfg,frame,report,False)
                previous=None
                blocked=0
                continue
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
            if hive_gap(shot):
                y=lane_height(shot)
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
                if (gap_passed and not repeat_gap and cfg.get("return_to_hive")==BACK
                        and hive_gap(previous) and hive_gap(shot)):
                    report("Повторная остановка между ульями • проверяю проход")
                    repeat_gap=True
                    if not retreat_gap(io,frame,report):
                        raise RuntimeError("После отхода от улья проход не подтверждён. Остановка без Reset")
                    previous=None
                    blocked=0
                    continue
                if recovered and blue_end(shot):
                    io.hold("S",.63)
                    return sweep_back(io,cfg,frame,report)
                if recovered and key == "A" and cfg.get("return_to_hive") == BACK:
                    # Near the hive wall the left sweep can be blocked even
                    # though the owned hive is reachable from the other side.
                    # Reuse the bounded right sweep; retain the final safe stop.
                    report("Путь слева заблокирован • проверяю ряд справа")
                    break
                if recovered:
                    report(f"Нет движения • проход {key}, шаг {i+1}/{count}, "
                           f"отход уже использован на {recovered_direction}, площадка {y}")
                    raise RuntimeError("Нет движения после обхода. Остановка без Reset")
                report("Нет движения у ульев • отхожу от стены")
                report(f"Ищу выход • направление {key}, шаг {i+1}/{count}, площадка {y}")
                at_slab = (key=="D" and cfg.get("return_to_hive")==BACK
                           and slab_edge(previous) and slab_edge(shot))
                recovered = True
                recovered_direction = key
                previous = None
                blocked = 0
                if at_slab:
                    retreat_slab(io,frame,report)
                    continue
                io.hold("S", .32)
                io.hold(key + " SPACE", .15)
                continue
            previous = shot
            io.hold(key,.36)
    if right_wall(frame()):
        report("Стена рядом с синим ульем • возвращаюсь к ряду")
        io.hold("A",1.3)
        approach_pads(io,cfg,frame,report,False)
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
    from pads import pad_ahead
    approached=False
    # Also inspect the landing of the last D step before declaring failure.
    for i in range(66):
        if i==31:
            approached=False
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
        # At the rim the backpack can dominate row() even while the actual
        # white disc is still ahead of us. Recheck before a short forward step.
        if (not approached or i==65) and pad_ahead(shot):
            io.hold("",.22)
            check=frame()
            if hint(check,"honey") or hint(check,"idle"):
                return
            if pad_ahead(check):
                report("Вижу белый круг впереди • подхожу к центру площадки")
                io.hold("W",.23)
                io.hold("",.32)
                approached=True
                shot=frame()
                if hint(shot,"honey") or hint(shot,"idle"):
                    io.hold("",.24)
                    shot=frame()
                    if hint(shot,"honey") or hint(shot,"idle"):
                        return
        if i==65:
            break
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
