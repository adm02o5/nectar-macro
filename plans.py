from updater import DATA
"""Настройки отдельных полей и задач. Интервалы в минутах."""
import json
import time
from pathlib import Path
import cv2
import vision
import pine
import navigation
from tasks.routes import PATTERNS

ROOT = Path(__file__).resolve().parent
CLOCK = DATA / "cooldowns.json"
FIELD = "Поля"
GROUPS = {
    FIELD: "Pine Tree Forest|Pepper Patch|Sunflower Field|Dandelion Field|Mushroom Field|Blue Flower Field|Clover Field|Spider Field|Bamboo Field|Strawberry Field|Pineapple Patch|Stump Field|Cactus Field|Pumpkin Patch|Rose Field|Mountain Top Field|Coconut Field",
    "События": "Mondo Chick|Vicious Bee|Windy Bee|Sprout|Puffshroom|Stick Bug|Meteor Shower|Memory Match|Honey Storm",
    "Мобы": "Ladybug|Rhino Beetle|Spider|Werewolf|Scorpion|Mantis|King Beetle|Tunnel Bear|Coconut Crab|Stump Snail",
    "Сбор": "Wealth Clock|Glue Dispenser|Royal Jelly Dispenser|Blueberry Dispenser|Strawberry Dispenser|Treat Dispenser|Honey Dispenser|Ant Pass Dispenser|Free Robo Pass Dispenser|Honeystorm|Gummy Bee",
    "Бустеры": "Field Booster|Red Field Booster|Blue Field Booster|Coconut Dispenser|Tropical Drink|Glitter|Enzymes|Oil|Blue Extract|Red Extract",
    "Кашпо": "Planter 1|Planter 2|Planter 3",
}
for group in GROUPS:
    GROUPS[group] = GROUPS[group].split("|")


def defaults(cfg):
    data = {}
    for group, names in GROUPS.items():
        for i, name in enumerate(names):
            old = cfg["timers"].get(name, {})
            field = group == FIELD
            is_pine = name == pine.NAME
            path = pine.RAMP + pine.FLIGHT if is_pine else navigation.OUT.get(name,old.get("route", []))
            item = dict(enabled=is_pine or bool(old.get("route")), order=i+1, route=path)
            if field:
                item.update(pattern=cfg["pattern"], step=cfg["step"], percent=round(cfg["full"]*100),
                            minutes=15, rounds=cfg["max_rounds"], mirror=False, width=1,
                            sprinkler=0, repeat=1, back=pine.BACK if is_pine else navigation.BACK.get(name,[]))
            else:
                item.update(interval=max(1,int(old.get("interval",3600)/60)), delay=0, image="",
                            interrupt=False, duration=0, pattern="Squares", step=.6,
                            action="E" if group=="Сбор" or i<4 and group=="Бустеры" else "—")
            data[name]=item
    return data


def parse(text):
    result=[]
    for i, line in enumerate(text.splitlines(),1):
        if not line.strip():
            continue
        try:
            keys, sec = line.upper().split()
            sec = float(sec.replace(",","."))
            combo = keys.removeprefix("@").split("+")
            if not 0 < sec <= 120 or (keys!="@" and not all(
                    k in "W A S D E R ESC ENTER SPACE 1 2 3 4 5 6 7".split() for k in combo)):
                raise ValueError
        except ValueError:
            raise ValueError(f"Строка маршрута {i} • пример W+D 1.2") from None
        result.append([keys,sec])
    return result


def active(plan, fields):
    names=[n for g,items in GROUPS.items() if (g==FIELD)==fields for n in items if plan[n]["enabled"]]
    return sorted(names,key=lambda n:plan[n]["order"])


def validate(plan):
    fields=active(plan,True)
    if not fields:
        raise ValueError("Включите хотя бы одно поле")
    for n in fields+active(plan,False):
        item=plan[n]
        if not item["route"]:
            raise ValueError(f"{n} • путь недоступен, отключите задачу")
        if isinstance(item["route"],str) and item.get("action","—")!="—" and not item.get("image"):
            raise ValueError(f"{n} • для действия нужен PNG цели. Выберите «—» для прохода без взаимодействия")
        if item.get("image"):
            template(item["image"])
    return fields


def template(path):
    img=cv2.imread(path)
    if img is None or min(img.shape[:2])<5 or img.std(axis=(0,1)).max()<5:
        raise ValueError(f"Нужен контрастный PNG • {path}")
    return img


class Schedule:
    """Задержка первого визита и сохранение времени последней попытки."""
    def __init__(self, plan, clock=CLOCK):
        self.plan, self.clock = plan, clock
        self.names=active(plan,False)
        self.last=json.loads(clock.read_text(encoding="utf-8")) if clock.exists() else {}
        self.start=time.time()
        self.pending=set()
        self.images={n:template(plan[n]["image"]) for n in self.names if plan[n]["image"] and not isinstance(plan[n]["route"],str)}
        self.check_at=0

    def scan(self, frame, during=False):
        now=time.time()
        if during and now<self.check_at:
            return []
        self.check_at=now+3
        shot=None
        for n in self.names:
            t=self.plan[n]
            if during and not t["interrupt"]:
                continue
            if now < self.last.get(n,0)+60*t["interval"] or now < self.start+60*t["delay"]:
                continue
            if n in self.images and n not in self.pending:
                if shot is None:
                    shot=frame()
                h,w=shot.shape[:2]
                if not vision.matches(shot,[0,0,w,h],self.images[n]):
                    continue
            self.pending.add(n)
        return [n for n in self.names if n in self.pending]

    def finish(self,n):
        self.pending.discard(n)
        self.last[n]=time.time()
        tmp=self.clock.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.last))
        tmp.replace(self.clock)
