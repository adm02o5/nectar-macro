"""Read the English quest log only inside the private Sober display."""
import os
import re
import struct
from difflib import SequenceMatcher
import subprocess
from pathlib import Path
import cv2
import numpy as np
from plans import FIELD, GROUPS, parse

ROOT=Path(__file__).resolve().parent
JOURNAL=ROOT/"journal.txt"


def ocr(img,psm=6):
    cmd=["tesseract","stdin","stdout","-l","eng","--psm",str(psm)]
    data=ROOT/"usr/share/tessdata"
    if (data/"eng.traineddata").exists():
        cmd.extend(["--tessdata-dir",str(data)])
    return subprocess.run(cmd,input=cv2.imencode(".png",img)[1].tobytes(),
        capture_output=True,timeout=8,check=True,env={**os.environ,"OMP_THREAD_LIMIT":"1"}).stdout.decode().strip()


def opened(f):
    if f.shape[:2]!=(1040,1280):
        raise ValueError("Для журнала нужен экран 1280 × 1040")
    border=f[180:959,4].astype(float)
    return ((abs(border-[222,195,150])<5).all(1) | (abs(border-[247,240,229])<5).all(1)).mean()>.55


def read(f):
    if not opened(f):
        raise ValueError("Журнал квестов не виден")
    big=cv2.resize(f[170:970,:306],None,fx=3,fy=3,interpolation=cv2.INTER_CUBIC)
    return ocr(255-cv2.inRange(big,(0,0,0),(95,95,95)))


def targets(text):
    result=[]
    for part in re.split(r"(?i)\b(?:collect|defeat|discover|reach)\b",text)[1:]:
        goal=" ".join(part.split()[:14]).lower()
        if 'complete!' in goal:
            continue
        if 'pollen' in goal:
            for field in GROUPS[FIELD]:
                if field.lower() in goal and field not in result:
                    result.append(field)
        if "honey token" in goal and "Honey Tokens" not in result:
            result.append("Honey Tokens")
    return result


def pointer(io,x,y,mask):
    io.wait()
    with io.lock:
        if io.done or not io.active.is_set():
            raise RuntimeError("Ввод приостановлен")
        io.sock.sendall(struct.pack(">BBHH",5,0,x,y))
        try:
            io.sock.sendall(struct.pack(">BBHH",5,mask,x,y))
        finally:
            io.sock.sendall(struct.pack(">BBHH",5,0,x,y))
    io.hold("",.09)


def journal(io,frame):
    was_open=opened(frame())
    if not was_open:
        pointer(io,84,130,1)
        io.hold("",.45)
    pages=[]
    try:
        if not opened(frame()):
            raise ValueError("Не вижу журнал заданий")
        for _ in range(12):
            pointer(io,170,690,8)
        for i in range(12):
            shot=frame()
            if not opened(shot):
                break
            page=read(shot)
            if not page or any(SequenceMatcher(None,page,p).ratio()>.92 for p in pages):
                break
            pages.append(page)
            for _ in range(4):
                pointer(io,170,690,16)
            io.hold("",.22)
    finally:
        if not io.done and opened(frame()):
            if not was_open:
                pointer(io,84,130,1)
            pointer(io,640,520,0)
    if not pages:
        raise ValueError("Задания не распознаны")
    text="\n\n".join(pages)
    JOURNAL.write_text(text,encoding="utf-8")
    return text

DIALOG=dict(np.load(ROOT/"dialog.npz"))
NPCS=("Black Bear","Brown Bear","Dapper Bear","Polar Bear","Mother Bear","Science Bear","Panda Bear","Honey Bee","Bucko Bee","Riley Bee")

def white(a):
    return cv2.inRange(a,(200,200,200),(255,255,255))


def line(img):
    return ocr(cv2.resize(255-white(img),None,fx=3,fy=3),7)


def offered(f,name):
    if name not in NPCS or f.shape[:2]!=(1040,1280):return False
    if name=="Black Bear" and cv2.matchTemplate(white(f[58:155,520:840]),DIALOG["black"],cv2.TM_CCOEFF_NORMED).max()>.81:
        return True
    s=line(f[58:123,536:814])
    return name.lower() in s.lower() and re.search(r'^t..k to',s,re.I) is not None


def dialogue(io,frame,name,report):
    # Never click choices, stores, trade requests or item prompts.
    if name not in NPCS:raise ValueError("Неизвестный персонаж")
    pointer(io,640,520,0)
    seen=False
    for step in range(45):
        shot=frame()
        present=cv2.matchTemplate(white(shot[840:902,730:903]),DIALOG["more"],cv2.TM_CCOEFF_NORMED).max()
        if present<.8:
            if seen and offered(shot,name):
                return
            io.hold("",.45)
            if seen and step>1 and not (shot[867,502,0]>210 and shot[867,502,2]<110):
                return
            continue
        who=line(shot[674:725,390:690])
        if name.lower() not in who.lower():
            raise RuntimeError("Неподтверждённый собеседник • "+who)
        seen=True
        pointer(io,640,795,1)
        io.hold("",.42)
    raise RuntimeError("Диалог не завершён, проверьте окно игры")


def talk(io,frame,name,report):
    if not offered(frame(),name):
        raise RuntimeError("Не вижу Talk to "+name)
    report("Разговор • "+name)
    io.hold("E",.12)
    io.hold("",.9)
    dialogue(io,frame,name,report)
    pointer(io,640,520,0)

BLACK_ROUTE="W 0.85\nD 6.2\nS 1.26\nD 1.68\nW 0.75\nS 0.76"
BLACK_SLOTS=(2,6)


def black_route(slot):
    """Return a new copy for a confirmed hive. Keep saved timings untouched."""
    if slot not in BLACK_SLOTS:
        return []
    steps=parse(BLACK_ROUTE)
    if slot==6:
        # The rightmost hive is next to the cannon ramp.
        steps[1][1]=1.68
    return steps

def scan(io,frame,report):
    report("Читаю журнал…")
    text=journal(io,frame)
    todo=targets(text)
    report("Цели • "+(", ".join(todo) or "нет распознанных целей сбора"))
    return text,todo


def visit(io,cfg,frame,report,*,fresh_claim=False):
    import pine
    from tasks.routes import route
    name=cfg["npc"]
    if not offered(frame(),name):
        imported = cfg.get("_destinations",{}).get(name) if cfg.get("hive") in range(1,7) else None
        path=imported or cfg["npc_path"]
        if name=="Black Bear" and path==parse(BLACK_ROUTE):
            path=black_route(cfg.get("hive"))
        if not path:
            raise RuntimeError("Подойдите к "+name+" или укажите маршрут")
        at_start=fresh_claim
        for _ in range(3):
            io.hold("",.25)
            shot=frame()
            if not pine.empty(shot):
                raise RuntimeError("Для выхода к NPC нужен подтверждённый пустой рюкзак")
            at_start=at_start and pine.hint(shot,"idle")
        if at_start:
            report("Старт у только что занятого улья • без Reset")
        else:
            route(io,cfg,cfg["reset"])
            io.hold("",1)
            if not pine.at_hive(io,frame):
                raise RuntimeError("Стартовая позиция не подтверждена")
        if imported:
            import natro_routes
            natro_routes.execute(io,cfg,imported,frame,report)
        else:
            route(io,cfg,path)
        io.hold("",.45)
    before=JOURNAL.read_text(encoding="utf-8") if JOURNAL.exists() else ""
    talk(io,frame,name,report)
    if "talk to "+name.lower() in before.lower():
        io.hold("",1)
        if offered(frame(),name):
            talk(io,frame,name,report)
    report("Диалог завершён • проверка журнала")
    io.hold("",.7)
    text,todo=scan(io,frame,report)
    if "talk to "+name.lower() in text.lower():
        report("Сдача не подтверждена")
    return text,todo
