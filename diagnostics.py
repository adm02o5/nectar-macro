"""Local, bounded route trials. Never send input from the recorder or the replay."""
from collections import Counter, deque
from datetime import datetime
from pathlib import Path
import json
import os
import threading
import time

import cv2
import navigation
import natro_routes
import pine
import plans
import quests
from tasks.routes import route
import vision

QUEUE = "Очередь из «Сбора»"
ALL_FIELDS = "Все поля"
ALL_ROUTES = "Все маршруты"
FIELDS = tuple(plans.GROUPS[plans.FIELD])
OUT = {pine.NAME: pine.RAMP + pine.FLIGHT, **navigation.OUT}
BACK = {pine.NAME: pine.BACK, **navigation.BACK}
FPS = 2
WINDOW = 15
MAX_BYTES = 200 * 1024 * 1024


def prepare(cfg, choice, count, seconds):
    """Make an isolated diagnostic plan without changing saved settings."""
    if not 1 <= count <= 100 or seconds not in (20, 60, 180):
        raise ValueError("Выберите от 1 до 100 попыток и длительность сбора.")
    cfg = natro_routes.prepare(cfg)
    imported = natro_routes.enabled(cfg)
    single = choice in cfg.get("_destinations",{})
    if single:
        # The application expects one valid scheduled field. This placeholder
        # is never travelled: the diagnostic target overrides the scheduler.
        names = [pine.NAME]
    elif choice in (ALL_FIELDS, ALL_ROUTES):
        names = list(FIELDS)
    elif choice == QUEUE:
        names = plans.active(cfg["plan"], True)
    else:
        names = [choice]
    if not names or not set(names).issubset(OUT):
        raise ValueError("Выберите поле или добавьте его в очередь.")
    paired = FIELDS if imported else tuple(BACK)
    plan = {n: dict(item, enabled=False) for n, item in cfg["plan"].items()}
    targets = {}
    for name in names:
        if not imported:
            plan[name].update(route=OUT[name], back=BACK.get(name, []))
        plan[name].update(enabled=True, repeat=1, minutes=seconds / 60, rounds=0)
        targets[name] = plans.FIELD
    if single:
        group = next((g for g,items in plans.GROUPS.items() if choice in items), "Другие точки")
        if choice in quests.NPCS:
            group = "NPC"
        elif choice.startswith("Кашпо •"):
            group = "Кашпо"
        targets = {choice:group}
    if choice == ALL_ROUTES:
        targets.update(dict.fromkeys(quests.NPCS, "NPC"))
        for group, items in plans.GROUPS.items():
            if group != plans.FIELD:
                targets.update(dict.fromkeys(items, group))
        for name in cfg.get("_destinations",{}):
            targets.setdefault(name, "Кашпо" if name.startswith("Кашпо •") else "Другие точки")
    if choice in (ALL_FIELDS, ALL_ROUTES):
        # Check movement-only destinations before any collection can strand us.
        names = sorted(targets, key=lambda n: (n in FIELDS, n in paired, n != pine.NAME if imported else n == pine.NAME))
        targets = {n: targets[n] for n in names}
    return dict(cfg, plan=plan, quest_mode=False, auto_npc=False,
                _trials=len(targets) if choice in (ALL_FIELDS, ALL_ROUTES) else count,
                _targets=targets, _seconds=seconds, _paired=paired)


def path_for(cfg, name, group):
    if group == plans.FIELD:
        return cfg["plan"][name]["route"], ""
    if name in cfg.get("_destinations",{}):
        return cfg["_destinations"][name], ""
    if group == "NPC":
        raw = cfg.get("npc_routes", {"Black Bear": quests.BLACK_ROUTE}).get(name, "")
        try:
            steps = plans.parse(raw)
        except ValueError:
            return [], "Неверный маршрут NPC"
        if name == "Black Bear" and steps == plans.parse(quests.BLACK_ROUTE):
            steps = quests.black_route(cfg["hive"])
            if not steps:
                return [], "Black Bear • нужен улей 2 или 6"
    else:
        steps = cfg["plan"][name].get("route")
    if not steps:
        return [], "Нет маршрута"
    # Saved task paths are user-defined. Do not trigger interactions, items or Reset.
    try:
        for keys, duration in steps:
            if (not 0 < duration <= 120 or not isinstance(keys, str)
                    or not set(keys.removeprefix("@").split("+")) <= {"W","A","S","D","SPACE",""}):
                return [], "Нужна проверка команд"
    except (TypeError, ValueError):
        return [], "Неверный маршрут"
    return steps, ""


def visit(io, cfg, frame, report, trial):
    """Arrival only. Do not claim rewards, click a tool or accept a quest."""
    name, group = trial["field"], trial["group"]
    if group == plans.FIELD:
        before = navigation.field_notice(frame())
        navigation.depart(io, {**cfg, **cfg["plan"][name]}, name, frame, report)
        trial["stage"] = "Посадка"
        for _ in range(3):
            io.hold("", .55)
            shot = frame()
            actual = navigation.field_notice(shot)
            # An old notification in the corner does not prove this landing.
            if actual == before:
                actual = None
            elif not actual:
                before = None
            if actual and actual != name:
                raise RuntimeError(f"В уведомлениях {actual}, ожидалось {name}")
            if actual == name:
                trial["confirmed"] = True
                return
            if not navigation.visible(shot, name):
                raise RuntimeError("Не вижу цветы после посадки")
        return
    path, reason = path_for(cfg, name, group)
    if reason:
        raise RuntimeError(reason)
    origin = frame()
    if isinstance(path,str):
        natro_routes.execute(io,cfg,path,frame,report)
    else:
        route(io, cfg, path)
    io.hold("", .45)
    trial["stage"] = "Проверка цели"
    if group == "NPC":
        if not quests.offered(frame(), name):
            raise RuntimeError("Не вижу Talk to " + name)
    else:
        shot = frame()
        if pine.stalled(origin, shot):
            raise RuntimeError("Нет движения • кадр не отличим от старта")
        image = cfg["plan"].get(name,{}).get("image")
        if not image:
            return
        marker = plans.template(image)
        area = [0,0,1280,1040]
        if not vision.matches(shot, area, marker):
            raise RuntimeError("Ориентир цели не найден")
        if vision.matches(origin, area, marker):
            return  # A persistent HUD icon is not a destination marker.
    trial["confirmed"] = True


def classify(exc, stage):
    text = str(exc).lower()
    for words, category in (
        (("интерфейс", "фокус", "кадр", "grim"), "Изображение игры"),
        (("шкала", "шкалы", "рюкзак", "заполнени"), "Рюкзак"),
        (("нет движения", "застрял"), "Застревание"),
        (("площадок", "ряд ульев"), "Поиск ряда"),
        (("свой улей", "слот"), "Поиск улья"),
        (("make honey", "конвертац"), "Конвертация"),
        (("пушк", "cannon"), "Пушка"),
        (("цветы", "уведомлен", "название поля", "посадк"), "Посадка"),
        (("клавиатур", "no such device"), "Клавиатура"),
    ):
        if any(word in text for word in words):
            return category
    return stage


def write_file(path, data):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(data, encoding="utf-8")
    tmp.replace(path)


class Recorder:
    """Independent sampling covers long key holds with no decision frames."""
    def __init__(self, capture):
        self.capture = capture
        self.images = deque(maxlen=FPS * WINDOW)
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.thread = threading.Thread(target=self.loop, daemon=True)
        self.missed = 0

    def add(self, shot, now):
        if shot.shape != (1040,1280,3):
            raise ValueError("Неверный размер кадра")
        ok, jpg = cv2.imencode(".jpg", shot, [cv2.IMWRITE_JPEG_QUALITY, 86])
        if ok:
            with self.lock:
                self.images.append((now, jpg))

    def loop(self):
        while not self.stop.is_set():
            start = time.monotonic()
            try:
                self.add(self.capture(), start)
            except Exception:
                # A missing frame must not stop the hotkey listener or the route.
                self.missed += 1
            self.stop.wait(max(.01, 1 / FPS - (time.monotonic() - start)))

    def save(self, directory, since, now):
        with self.lock:
            images = [(t, jpg) for t, jpg in self.images if max(since, now-WINDOW) <= t <= now]
        if not images:
            return "Нет доступных кадров"
        if sum(p.stat().st_size for p in directory.parent.glob("error-*/*.jpg")) + sum(
                jpg.nbytes for _, jpg in images) > MAX_BYTES:
            return "Лимит кадров серии 200 МБ"
        directory.mkdir(mode=0o700)
        for i, (t, jpg) in enumerate(images):
            (directory / f"{i:02d}-{now-t:05.2f}s.jpg").write_bytes(jpg.tobytes())
        return f"{directory.name} • {len(images)} кадров • до {now-images[0][0]:.1f} с"


def replay(directory):
    """Re-evaluate saved images with today's detectors. No game or controller."""
    import pads
    import red_ledge
    result = []
    for path in sorted(directory.glob("error-*/*.jpg")):
        shot = cv2.imread(str(path))
        if shot is None or shot.shape != (1040,1280,3):
            continue
        result.append(dict(frame=path.relative_to(directory).as_posix(),
                           row_y=pads.row(shot), distant=bool(pads.distant_row(shot)),
                           club=bool(pads.club_pad(shot)),
                           red_edge=bool(red_ledge.shifted_edge(shot)),
                           honey=bool(pine.hint(shot, "honey"))))
    if not result:
        return "В серии нет кадров ошибок"
    write_file(directory/"replay.json", json.dumps(result, indent=2))
    return (f"Кадров {len(result)}   •   Площадка {sum(r['row_y'] is not None for r in result)}"
            f"   •   CLUB {sum(r['club'] for r in result)}   •   Край базы {sum(r['red_edge'] for r in result)}"
            f"   •   Make Honey {sum(r['honey'] for r in result)}")


def summary(data, compact=False):
    rows = data["attempts"]
    totals = Counter(r["result"] for r in rows)
    lines = [f"{data['status']}  ·  {len(rows)}/{data['target']} проверок",
             f"Подтверждено {totals['ok']}    Ошибок {totals['error']}    Без подтверждения {totals['unknown']}",
             f"Пропущено {totals['skip']}    Прервано {totals['stop']}    Осталось {data['target']-len(rows)}",
             f"Сбор до {data['seconds']} с    Улей {data['hive']}    Скорость {data['speed']}"]
    reasons = Counter(r["category"] for r in rows if r["result"] == "error")
    lines.append(f"Маршруты • {data.get('mode','Nectar')}")
    tested_count = totals["ok"] + totals["error"] + totals["unknown"]
    if tested_count:
        lines.append(f"Подтверждено {totals['ok']/tested_count:.0%} из {tested_count} попыток без пропусков")
    if reasons:
        lines += ["", "   ·   ".join(f"{k} × {v}" for k,v in reasons.most_common())]
    if data.get("note"):
        lines += ["", data["note"]]
    if compact:
        for group in dict.fromkeys(data["targets"].values()):
            group_rows = [r for r in rows if r["group"] == group]
            done = [r for r in group_rows if r["result"] not in ("skip","stop")]
            lines.append(f"{group} • подтверждено {sum(r['result']=='ok' for r in done)}/{len(done)}")
        issues = Counter((r["field"],r["stage"],r["message"]) for r in rows
                         if r["result"] in ("error","unknown"))
        lines += [f"{name} • {stage} • {msg} × {n}" for (name,stage,msg),n in issues.most_common()]
        return "\n".join(lines)
    group = None
    for name, category in sorted(data["targets"].items(), key=lambda item:item[1] != plans.FIELD):
        if group != category:
            group = category
            lines += ["", "Диспенсеры" if group == "Сбор" else group]
        entries = [r for r in rows if r["field"] == name]
        tested = [r for r in entries if r["result"] not in ("skip","stop")]
        if not entries:
            desc = "Не запускался"
        elif not tested:
            desc = entries[-1]["message"]
        else:
            ok = sum(r["result"] == "ok" for r in tested)
            errors = sum(r["result"] == "error" for r in tested)
            desc = f"Подтверждено {ok}/{len(tested)}  ·  Ошибок {errors}"
            if name in data["paired"]:
                desc += f"  ·  Мёд {sum(r['converted'] for r in tested)}/{sum(r['returning'] for r in tested)}"
            if len(tested) != ok + errors:
                desc += f"  ·  Без подтверждения {len(tested)-ok-errors}"
        lines.append(f"  {name}    {desc}")
    for r in reversed(rows):
        if r["result"] == "skip":
            continue
        lines += ["", f"#{r['number']}  {r['field']}  ·  {r['stage']}  ·  {r['elapsed']} с  ·  {r['peak']}%",
                  r["message"]]
        if r.get("recording"):
            lines.append(r["recording"])
    return "\n".join(lines) + "\n"


class Series:
    def __init__(self, root, cfg, record, notify):
        self.folder = root / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        self.folder.mkdir(mode=0o700, parents=True)
        self.notify = notify
        self.record = record
        self.recorder = None
        self.current = None
        self.data = dict(target=cfg["_trials"], seconds=cfg["_seconds"],
                         paired=list(cfg["_paired"]), mode=cfg.get("route_mode","Nectar"),
                         bees=cfg.get("route_bees",0), targets=cfg["_targets"], attempts=[], status="Подготовка",
                         hive=cfg["hive"], speed=cfg["speed"], note="")
        self.persist()

    def persist(self):
        write_file(self.folder/"report.json", json.dumps(self.data, ensure_ascii=False, indent=2))
        write_file(self.folder/"report.txt", summary(self.data))
        self.notify(("diagnostic", self.folder))

    def stage(self, name):
        self.current["stage"] = name

    def log(self, message):
        if message.startswith("Ищу свой улей"):
            self.stage("Поиск улья")
        if not message.startswith("Рюкзак "):
            events = self.current["events"]
            events.append([round(time.monotonic()-self.started, 2), message])
            del events[:-60]
        self.notify(message)

    def finish(self, result, message, exc=None):
        r = self.current
        now = time.monotonic()
        r.update(result=result, message=message, elapsed=round(now-self.started, 1))
        if exc is not None or result == "unknown":
            r["category"] = classify(exc, r["stage"]) if exc else "Без подтверждения"
            if self.recorder:
                try:
                    r["recording"] = self.recorder.save(
                        self.folder/f"error-{r['number']:03d}", self.started, now)
                except OSError as err:
                    r["recording"] = f"Ошибка записи кадров • {err}"
        self.data["attempts"].append(r)
        self.current = None
        self.persist()

    def close(self, reason):
        # Also handles cancellation or a failure before the first departure.
        if self.data["status"] == "Завершено":
            return
        self.data.update(status="Остановлено", note=reason)
        if self.current is not None:
            if reason.startswith(("Потеря клавиатуры", "Ошибка •")):
                self.finish("error", reason, RuntimeError(reason))
            else:
                self.finish("stop", reason)
        else:
            self.persist()

    def run(self, io, cfg, honey, env):
        import main
        if self.record:
            # Never capture the desktop, including a foreground Windows client.
            isolated = (isinstance(env, dict) and env.get("WAYLAND_DISPLAY")
                        and env["WAYLAND_DISPLAY"] != os.environ.get("WAYLAND_DISPLAY","wayland-0")
                        and "WAYLAND_SOCKET" not in env)
            if isolated or getattr(env, "background", False):
                self.recorder = Recorder(lambda: vision.capture("", env))
                self.recorder.thread.start()
            else:
                self.data["note"] = "Кадры отключены • нужен отдельный дисплей или фоновое окно"
                self.notify(self.data["note"])
        try:
            self._trials(io, cfg, honey, env, main.run)
        finally:
            if self.recorder:
                self.recorder.stop.set()
                self.recorder.thread.join(3.5)

    def _trials(self, io, cfg, honey, env, run):
        names = list(self.data["targets"])
        self.data.update(hive=cfg["hive"], speed=cfg["speed"])
        for i in range(len(self.data["attempts"]), self.data["target"]):
            io.wait()
            name = names[i % len(names)]
            group = self.data["targets"][name]
            self.started = time.monotonic()
            self.current = dict(number=i+1, field=name, group=group, stage="Подготовка", peak=0,
                                hive=cfg["hive"], speed=cfg["speed"],
                                confirmed=False, returning=False, converted=False,
                                fresh_empty_reads=0, events=[])
            self.data["status"] = f"Идёт проверка #{i+1} • {name}"
            _, skip = path_for(cfg, name, group)
            if skip:
                self.current.update(result="skip", message=skip, elapsed=0)
                self.data["attempts"].append(self.current)
                self.current = None
                continue
            self.persist()
            self.log(f"Диагностика {i+1}/{self.data['target']} • {name}")
            try:
                run(io, dict(cfg, _diagnostic=self), honey, self.log, env)
                if name in self.data["paired"] and not self.current["converted"]:
                    raise RuntimeError("Нет подтверждения конвертации")
            except Exception as exc:
                io.release()
                retry = self.current["stage"] not in ("Подготовка", "Возрождение")
                self.finish("error", str(exc), exc)
                self.notify(f"Ошибка • {name} • {exc}")
                if not retry and i+1 < self.data["target"]:
                    self.close("Не подтверждён безопасный старт. Проверьте игру.")
                    return
            else:
                if self.current["confirmed"]:
                    self.finish("ok", "Мёд сдан • 3 пустых замера" if name in self.data["paired"] else "Цель подтверждена")
                else:
                    self.finish("unknown", "Путь пройден, цель не подтверждена" +
                                (" • мёд сдан" if name in self.data["paired"] else ""))
            if i+1 < self.data["target"]:
                try:
                    # Even a failed trip may leave pollen. Never Reset to recover it.
                    pine.require_empty(io, lambda: vision.check_game(vision.capture("",env)))
                except Exception as check:
                    last = self.data["attempts"][-1]
                    if self.recorder and not last.get("recording"):
                        try:
                            last["recording"] = self.recorder.save(
                                self.folder/f"error-{i+1:03d}", self.started, time.monotonic())
                        except OSError as err:
                            last["recording"] = f"Ошибка записи кадров • {err}"
                    self.close(f"Остановка без Reset • {check}. Проверьте игру и сдайте пыльцу у улья.")
                    return
        self.data["status"] = "Завершено"
        self.persist()
        self.notify("Диагностика завершена • результаты в отчёте")
