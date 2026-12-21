"""Opt-in Natro path adapter. See natro/NOTICE.md and natro/LICENSE.md."""
from functools import lru_cache
import json
from pathlib import Path
import re

import pine

MODES = ("Nectar", "Natro · пушка", "Natro · пешком")
NPC = {"Black Bear":"black", "Brown Bear":"brown", "Bucko Bee":"bucko",
       "Honey Bee":"honey", "Polar Bear":"polar", "Riley Bee":"riley"}
TASK = {
    "Wealth Clock":"gtc-clock", "Glue Dispenser":"gtc-gluedis",
    "Royal Jelly Dispenser":"gtc-royaljellydis", "Blueberry Dispenser":"gtc-blueberrydis",
    "Strawberry Dispenser":"gtc-strawberrydis", "Treat Dispenser":"gtc-treatdis",
    "Honey Dispenser":"gtc-honeydis", "Ant Pass Dispenser":"gtc-antpass",
    "Honeystorm":"gtc-honeystorm", "Free Robo Pass Dispenser":"gtc-robopass",
    "Field Booster":"gtb-mountain", "Red Field Booster":"gtb-red", "Blue Field Booster":"gtb-blue",
}
OTHER = {
    "Wind Shrine":"windshrine", "Blender":"blender", "Candles":"candles",
    "Coconut Dispenser":"coconutdis", "Extreme Memory Match":"extrememm",
    "Beesmas Feast":"feast", "Gingerbread House":"gingerbread", "Honey Leaderboard":"honeylb",
    "Lid Art":"lidart", "Mega Memory Match":"megamm", "Night Memory Match":"nightmm",
    "Memory Match":"normalmm", "Robo Party Delevel":"rbpdelevel", "Gummy Beacon":"gummybeacon",
    "Samovar":"samovar", "Snow Machine":"snowmachine", "Sticker Printer":"stickerprinter",
    "Sticker Stack":"stickerstack", "Stockings":"stockings", "Winter Memory Match":"wintermm",
    "Honey Wreath":"wreath",
}
TASK.update({name:"gtc-"+key for name,key in OTHER.items()})
KEYS = {"W","A","S","D","SPACE","E","COMMA","DOT","LEFTSHIFT"}


def field_id(name):
    return name.removesuffix(" Forest").removesuffix(" Field").removesuffix(" Patch").replace(" ","").lower()


def destinations(fields):
    return {**TASK, **{n:"gtq-"+k for n,k in NPC.items()},
            **{"Кашпо • "+n:"gtp-"+field_id(n) for n in fields}}


def enabled(cfg):
    return cfg.get("route_mode") in MODES[1:]


@lru_cache(maxsize=1)
def catalog():
    return json.loads(Path(__file__).with_name("natro").joinpath("routes.json").read_text(encoding="utf-8"))


def prepare(cfg):
    """Override only the run copy. Never write imported commands to plans.json."""
    if not enabled(cfg):
        return cfg
    from plans import GROUPS, FIELD
    routes = destinations(GROUPS[FIELD])
    plan = {n:dict(item) for n,item in cfg["plan"].items()}
    for n in GROUPS[FIELD]:
        suffix = field_id(n)
        plan[n].update(route="gtf-"+suffix, back="wf-"+suffix)
    for n in TASK.keys() & plan.keys():
        plan[n]["route"] = TASK[n]
    required = set(routes.values()) | {p+field_id(n) for n in GROUPS[FIELD] for p in ("gtf-","wf-")}
    if required != set(catalog()):
        raise ValueError("Неполный каталог Natro • пересоберите маршруты")
    return dict(cfg, plan=plan, _destinations=routes)


def expand(ops, slot, flags):
    for op in ops:
        if op[0] == "if":
            yield from expand(op[2] if flags[op[1]] else op[3], slot, flags)
        elif op[0] == "slot":
            yield from expand(op[1].get(str(slot), op[1]["default"]), slot, flags)
        elif op[0] == "loop":
            for _ in range(op[1]):
                yield from expand(op[2], slot, flags)
        else:
            yield op


def timeline(name, cfg):
    """Preflight the entire path. Only the inspected movement vocabulary is allowed."""
    slot = 7 - int(cfg["hive"])  # Natro counts from the ramp, Nectar from the left
    speed = float(cfg["speed"])
    bees = int(cfg.get("route_bees", 0))
    if not (1 <= slot <= 6 and 10 <= speed <= 80 and 0 <= bees <= 50):
        raise ValueError("Проверьте скорость, номер улья и число пчёл")
    cannon = cfg["route_mode"] == MODES[1]
    flags = dict(walk=not cannon, cannon=cannon, walk_or_under25=not cannon or bees < 25,
                 cannon25=cannon and bees >= 25, over25=bees > 25, under12=bees < 12)
    ops = list(expand(catalog()[name], slot, flags))
    # Use Nectar's HUD-guided approach from the hive, not a second ramp walk.
    result, held = [], set()
    delay = 0

    def hold(seconds, *extra):
        keys = held.union(extra)
        if not keys <= KEYS or not 0 < seconds <= 90:
            raise ValueError(f"Некорректный шаг • {name}")
        result.append((" ".join(sorted(keys)),seconds))

    def walk(distance,*keys):
        if distance == "honey_side":
            distance = 9.2*(7-slot)+10
        hold(4*distance/speed,*keys)

    for i, (op,*args) in enumerate(ops):
        if op == "toramp":
            if i+1 < len(ops) and ops[i+1][0] == "tocannon":
                continue
            walk(5,"W")
            walk(9.2*slot-4,"D")
        elif op == "tocannon":
            if i != 1 or ops[0][0] != "toramp":
                raise ValueError(f"Неизвестная позиция пушки • {name}")
            result.append(("#cannon",0))
        elif op == "down":
            key, = args
            if key == "E":
                if held:
                    raise ValueError(f"Взаимодействие в движении • {name}")
                result.append(("#prompt",0))
            held.add(key)
        elif op == "up":
            held.discard(args[0])
        elif op == "tap":
            key, repeat = args
            if key == "E" or not 1 <= repeat <= 4:
                raise ValueError("Недопустимая команда")
            for _ in range(repeat):
                hold(.055,key)
                hold(.045+delay)
        elif op == "delay":
            delay = args[0]/1000
        elif op == "walk":
            walk(*args)
        elif op == "ms":
            hold(args[0]/1000)
        elif op == "jump":
            start = len(result)
            hold(.1,"SPACE")
            for _, distance,*keys in args:
                walk(distance,*keys)
            rest = 1.4-sum(t for _,t in result[start:])
            if rest > .001:
                hold(rest)
        else:
            raise ValueError(f"Неизвестная команда • {op}")
    if sum(t for _,t in result)>300 or not result:
        raise ValueError(f"Проверьте длину маршрута • {name}")
    return result


def prompt(shot, name):
    """Return devices need a distinct prompt. Never press E on an arbitrary dialog."""
    if not name.startswith("wf-"):
        return pine.hint(shot,"fire")
    from quests import line
    text = re.sub(r"[^a-z]+"," ",line(shot[58:135,480:845]).lower())
    if name in ("wf-bamboo","wf-blueflower"):
        return "blue" in text and ("portal" in text or "teleport" in text)
    if name in ("wf-stump","wf-pineapple"):
        return "yellow" in text and "cannon" in text
    return name == "wf-pinetree" and "cannon" in text and "fire" in text


def execute(io,cfg,name,frame,report):
    steps = timeline(name,cfg)
    report(f"Маршрут • {name} • улей {cfg['hive']}")
    batch = []
    try:
        for keys,sec in steps:
            if not keys.startswith("#"):
                batch.append((keys,sec))
                continue
            if batch:
                io.sequence(batch)
                batch = []
            if keys == "#cannon":
                pine.cannon(io,cfg,frame,report)
            else:
                for _ in range(4):
                    if prompt(frame(),name):
                        break
                    io.hold("",.2)
                else:
                    raise RuntimeError(f"Нет подсказки пушки или портала • {name} • E отменена")
        if batch:
            io.sequence(batch)
    finally:
        io.release()


def home(io,cfg,frame,report):
    report("Пешком к ульям")
    execute(io,cfg,cfg["return_to_hive"],frame,report)
    io.hold("",.35)
    pine.search(io,cfg,frame,report)
