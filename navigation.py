"""Private-display field presets. Travel estimates need live verification."""
import cv2
import numpy as np
import pine
from tasks.routes import route

def glide(keys,delay,leg,tail=""):
    return pine.steps(f"E/.1 {keys}/{delay} {keys}+SPACE/.09 {keys}/.11 {keys}+SPACE/.09 {keys}/{leg} "+tail+" SPACE/.1 /1.6")

AIR={
    "Bamboo Field":glide("A",1.25,.78,"/1.2"),
    "Blue Flower Field":glide("A",.675,1.77,"/1.25"),
    "Cactus Field":glide("S+D",1.04,.015,"/2.5"),
    "Clover Field":glide("W+A",1.13,.015,"/3.6"),
    "Mountain Top Field":pine.steps("E/.1 /2.9 W/.72 D/.12"),
    "Pineapple Patch":glide("A",1.85,2.5,"S/1.15"),
    "Stump Field":glide("A",1.85,2.5,"A+S/.9 A/1.65"),
    "Pumpkin Patch":glide("S+D",.95,2.43,"S/.5 /0.6"),
    "Rose Field":glide("D",.62,.02,"/3.02"),
    "Spider Field":glide("S",1.12,.02,"/.24"),
    "Strawberry Field":glide("D+S",.70,1.44)
}
hill=pine.steps("W/.85 D/6.2 D+SPACE/.14 D/.25 D+W/.25 D/3.68 SPACE/.24 D/.47 W/.62 D/.37 SPACE/.23 W/.82 A+W/.28 W/.95 W+D/1.36 W+SPACE/.16 W/1.1 W+SPACE/.17 W/2.18")
WALK={
    "Dandelion Field":pine.steps("S/3.65"),
    "Mushroom Field":pine.steps("S/3.6 S/3.25 D/2.23 W/.68"),
    "Sunflower Field":pine.steps("W/.85 D/6.2 S/1.22 S+D/.88 S/3.55"),
    "Coconut Field":hill+pine.steps("A/1.62"),
    "Pepper Patch":hill+pine.steps("W+SPACE/.18 W/2.4 W+D/1.1 W+D+SPACE/.27 D/4 D+SPACE/.28 D/1.5 S/.18")
}
OUT={**WALK,**{n:pine.RAMP+flight for n,flight in AIR.items()}}
NEAR=pine.steps("W/2.5 W+SPACE/.15 W/2.2 W+SPACE/.15 W/2.4 A/.85 W+SPACE/.15 W/3.5")
BACK={"Mushroom Field":NEAR,"Dandelion Field":pine.steps("W/1.5 W+SPACE/.14 W/3.1"),
      "Sunflower Field":pine.steps("W/2 W+SPACE/.15 W/3.8")}
RED={"Mushroom Field","Rose Field","Pepper Patch","Strawberry Field"}
BLUE={"Blue Flower Field","Bamboo Field","Stump Field",pine.NAME}

def coverage(f,name):
    hsv=cv2.cvtColor(f[350:875],cv2.COLOR_BGR2HSV)
    h,s,v=cv2.split(hsv)
    red=((h<10)|(h>171))&(s>100)&(v>76)
    blue=(h>102)&(h<135)&(s>85)&(v>53)
    white=(s<55)&(v>120)
    grass=(h>34)&(h<95)&(s>55)&(v>40)
    pixels=red if name in RED else blue if name in BLUE else (red|blue|white)
    # Ignore the avatar, HUD and large solid structures.
    score=[]
    for col in (slice(32,478),slice(803,1249)):
        mask=pixels[:,col].astype('uint8')
        stats=cv2.connectedComponentsWithStats(mask)[2][1:]
        count=sum(1 for x,y,w,b,a in stats if 34<a<9400 and 6<w<145 and 5<b<126)
        score.append(min(1.,count/8)*min(1.,grass[:,col].mean()/.24))
    return np.array(score)

def correct(io,frame,name,report):
    left,right=coverage(frame(),name)
    if min(left,right)>.20 or max(left,right)<.42:return False
    key="A" if left>right else "D"
    io.hold(key,.16)
    io.hold("",.18)
    if min(coverage(frame(),name))<=min(left,right):
        io.hold("D" if key=="A" else "A",.16)
        return False
    report(f"Поправка по цветам • {key}")
    return True

def builtin(name,path):
    return name in OUT and path==OUT[name]


def depart(io,cfg,name,frame,report):
    path=cfg["route"]
    if isinstance(path,str) and path.startswith("gtf-"):
        import natro_routes
        natro_routes.execute(io,cfg,path,frame,report)
        io.hold("",.45)
        shot = frame()
        if not visible(shot,name) and not (name==pine.NAME and pine.flowers(shot)):
            raise RuntimeError(f"{name} • после посадки не видно подходящих цветов")
        return
    if name==pine.NAME:
        pine.to_field(io,cfg,frame,report)
        return
    if not builtin(name,path):
        route(io,cfg,path)
        return
    if name in AIR:
        pine.cannon(io,cfg,frame,report)
        route(io,cfg,AIR[name])
    else:
        if name in ("Dandelion Field","Mushroom Field"):
            delta=int(cfg["hive"])-2
            if delta:
                io.hold("A" if delta>0 else "D",1.13*abs(delta))
        route(io,cfg,path)
    io.hold("",.45)
    if not visible(frame(),name):
        correct(io,frame,name,report)
        if not visible(frame(),name):
            raise RuntimeError(f"{name} • после посадки не видно подходящих цветов")


def visible(f,name):
    return coverage(f,name).max()>.28


def field_notice(f):
    from quests import ocr
    from plans import GROUPS,FIELD
    part=f[886:1024,913:1267]
    blue=cv2.inRange(part,(90,35,0),(255,155,90))
    if blue.mean()<6:return None
    text=ocr(255-cv2.inRange(cv2.resize(part,None,fx=3,fy=3),(160,160,160),(255,255,255))).lower()
    return next((n for n in GROUPS[FIELD] if n.lower() in text),None)


def pickup(io,frame,name,report):
    # Confirm a landing with an actual collection notification when possible.
    io.hold("",.36,click=True)
    io.hold("",.4)
    actual=field_notice(frame())
    if actual and actual!=name:
        raise RuntimeError(f"В уведомлениях {actual}, ожидалось {name}. Остановка")
    report(("Поле подтверждено • " if actual else "Название не подтверждено • ") + name)
    return bool(actual)


def dandelion_landmarks(frame):
    """Front meadow seen from the default camera, looking at the hive row."""
    import pads
    if not pine.field_fence(frame) or not pads.distant_row(frame):
        return False
    # White blooms with yellow centres embedded in turf on either side.
    crop=frame[350:865]
    hsv=cv2.cvtColor(crop,cv2.COLOR_BGR2HSV)
    turf=cv2.inRange(hsv,(35,63,42),(91,255,255))
    yellow=cv2.inRange(hsv,(14,75,80),(36,255,255))
    petals=cv2.inRange(hsv,(0,0,91),(180,58,255))
    heads=0
    for x,y,w,h,area in cv2.connectedComponentsWithStats(yellow)[2][1:]:
        if not (3<=w<=28 and 2<=h<=19 and area>5 and 22<x<1240 and 22<y<470):
            continue
        if 430<x<810: continue
        margin=max(18,int(w*1.7))
        if x<margin or y<margin: continue
        box=np.s_[y-margin:y+h+margin,x-margin:x+w+margin]
        if petals[box].mean()>45 and turf[box].mean()>65:
            heads+=1
            if heads>=3:return True
    return False
