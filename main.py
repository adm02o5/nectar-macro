import json
import subprocess
import time
import sys
from contextlib import ExitStack
from pathlib import Path
import cv2
import vision
import navigation, quests, tokens
import pine
import natro_routes
from plans import Schedule, validate
from tasks.routes import movement, PATTERNS
from tasks.routes import gather, route

ROOT = Path(__file__).resolve().parent


def convert(io, cfg, frame, honey, report=print):
    imported = isinstance(cfg.get("return_to_hive"),str) and cfg["return_to_hive"].startswith("wf-")
    if imported:
        natro_routes.home(io,cfg,frame,report)
    elif cfg.get("return_to_hive")==pine.BACK or cfg.get("return_to_hive") in navigation.BACK.values():
        pine.home(io,cfg,frame,report)
    else:
        route(io, cfg, cfg.get("return_to_hive") or cfg["reset"])
    diag = cfg.get("_diagnostic")
    if diag:
        diag.stage("Конвертация")
    for _ in range(15):
        shot = frame()
        if (cfg.get("pine_mode") and pine.hint(shot,"honey")) or (not imported and not diag and vision.matches(shot, cfg["prompt"], honey)):
            if not cfg.get("pine_mode") and vision.fill(shot, cfg) <= .01:
                raise RuntimeError("После Reset шкала пуста. Проверьте способ возврата")
            io.hold("E", .12)
            if cfg.get("pine_mode"):
                io.hold("",.75)
                verify=frame()
                if not pine.empty(verify) and pine.hint(verify,"honey"):
                    continue
            break
        io.hold("", .5)
    else:
        raise TimeoutError("Make Honey не найдена")
    empty = 0
    for _ in range(180):
        io.hold("", 1)
        shot=frame()
        if cfg.get("pine_mode") and _ in (5,11,17,23):
            if not pine.empty(shot):
                if pine.hint(shot,"honey"):
                    io.hold("E",.12)
                elif _==5 and not pine.hint(shot,"idle") and not pine.hint(shot,"stop"):
                    io.hold("D",.23)
                elif _==11 and not pine.hint(shot,"stop"):
                    io.hold("A",.39)
        clear=pine.empty(shot) if cfg.get("pine_mode") else vision.fill(shot,cfg)<=.01
        empty = empty + 1 if clear else 0
        if empty >= 3:
            if diag and diag.current["returning"]:
                diag.current.update(converted=True, fresh_empty_reads=empty)
            return
    raise TimeoutError("Конвертация не завершилась")


def run(io, cfg, honey, report=print, env=None):
    shadow = None
    if cfg.get("_shadow_enabled", False):
        try:
            from shadow_advisory import Monitor
            shadow = Monitor(report, enabled=True)
        except Exception:
            pass  # Advisory inference cannot prevent normal macro operation.
    try:
        return _run_with_shadow(io, cfg, honey, report, env, shadow)
    finally:
        if shadow is not None:
            shadow.close()


def _run_with_shadow(io, cfg, honey, report, env, shadow):
    diag = cfg.get("_diagnostic")
    probe = cfg.get("_landing_probe")
    if probe is not None and not probe.matches_env(env):
        cfg = {key: value for key, value in cfg.items() if key != "_landing_probe"}

    def frame():
        io.wait()
        for attempt in range(5):
            try:
                shot = vision.check_game(vision.capture(cfg["output"], env))
                if shadow is not None:
                    shadow.offer(shot, diag.current["stage"] if diag else "Кадр")
                return shot
            except (RuntimeError, subprocess.TimeoutExpired):
                if attempt==4:
                    raise
                io.hold("",.2)

    def read():
        reader = vision.read_fill if diag else vision.read_or_pause
        f,value = reader(frame,cfg,io,report)
        if value==0 and not pine.empty(f):
            numeric=vision.numeric_fill(f,cfg)
            if numeric is None:
                report("Шкала и счётчик расходятся • жду следующего замера")
                return .001
            value=numeric
        if diag and diag.current["stage"] == "Сбор" and value > 0 and not pine.empty(f):
            diag.current["peak"] = max(diag.current["peak"], round(float(value)*100, 2))
        report(f"Рюкзак {value:.1%}")
        return value

    plan=cfg["plan"]
    fields=validate(plan)
    scheduler=Schedule(plan)
    cycle=[n for n in fields for _ in range(plan[n]["repeat"])]
    index=0
    while True:
        if not pine.empty(frame()):
            if pine.hint(frame(),"honey"):
                convert(io,{**cfg,"pine_mode":True,"return_to_hive":[["@",.1]]},frame,honey)
            else:
                raise RuntimeError("Рюкзак не пуст. Вернитесь к своему улью для конвертации")
        if read() > .01:
            raise RuntimeError("Перед выходом от улья опустошите рюкзак")
        report("Возрождение у улья")
        if diag:
            name = diag.current["field"]
        elif cfg.get("quest_mode"):
            text,todo=quests.scan(io,frame,report)
            if cfg.get("auto_npc") and "talk to "+cfg["npc"].lower() in text.lower():
                text,todo=quests.visit(io,cfg,frame,report,
                                       fresh_claim=index==0 and cfg.get("_fresh_claim",False))
            choices=[n for n in cycle if n in todo]
            if choices:
                name=choices[index%len(choices)]
            elif "Honey Tokens" in todo and cfg.get("tokens"):
                name=cycle[index%len(cycle)]
            else:
                missing = [n for n in todo if n in plan and n not in cycle]
                if missing:
                    report("Добавьте в очередь на вкладке «Сбор» • "+", ".join(missing))
                else:
                    report("Нет активных целей на выбранных полях")
                return
        else:
            name=cycle[index%len(cycle)]
        chosen=name
        # A quest scan or a late bee can change the count after the initial read.
        pine.require_empty(io,frame)
        if diag:
            diag.stage("Возрождение")
        route(io,cfg,cfg["reset"])
        if not pine.at_hive(io,frame):
            raise RuntimeError("После Reset свой улей не найден. Проверьте слот")
        if diag:
            import diagnostics
            diag.stage("Выход")
            if chosen not in diag.data["paired"]:
                return diagnostics.visit(io, cfg, frame, report, diag.current)
        for name in scheduler.scan(frame):
            task=plan[name]
            report(f"Задача • {name}")
            if isinstance(task["route"],str):
                natro_routes.execute(io,cfg,task["route"],frame,report)
                # Imported routes are experimental. Never trigger a dispenser
                # or booster when its configured marker is absent.
                from plans import template
                if task["action"]!="—" and (not task.get("image") or
                        not vision.matches(frame(),[0,0,1280,1040],template(task["image"]))):
                    raise RuntimeError("Нет подтверждённого ориентира • "+name)
            else:
                route(io,cfg,task["route"])
            if task["action"]!="—":
                io.hold(task["action"],.16)
            end=time.monotonic()+task["duration"]
            while time.monotonic()<end:
                for key in PATTERNS[task["pattern"]].split():
                    if time.monotonic()>=end:
                        break
                    movement(io,{**cfg,**task},key)
            scheduler.finish(name)
            report(f"Маршрут завершён • {name}")
            pine.require_empty(io,frame)
            route(io,cfg,cfg["reset"])
        name=chosen
        item=plan[name]
        local={**cfg,**item,"full":item["percent"]/100,"max_rounds":item["rounds"],
               "return_to_hive":item["back"]}
        report(f"Поле • {name}  /  {item['pattern']}")
        local["pine_mode"]=True
        navigation.depart(io,local,name,frame,report)
        if diag:
            diag.stage("Посадка")
        confirmed=navigation.pickup(io,frame,name,report)
        if not confirmed and name!=pine.NAME and (isinstance(item["route"],str) or
                (name in navigation.BACK and navigation.builtin(name,item["route"]))):
            # Delayed pickup messages are common after a new connection. Stay
            # on the visually verified patch rather than moving off its edge.
            report("Жду название поля в уведомлении")
            aligned=0
            for _ in range(26):
                io.hold("",.65,click=True)
                shot=frame()
                actual=navigation.field_notice(shot)
                if actual:
                    if actual!=name:
                        raise RuntimeError(f"В уведомлениях {actual}, ожидалось {name}. Остановка")
                    confirmed=True
                    report(f"Поле подтверждено • {name}")
                    break
                if name=="Dandelion Field":
                    aligned=aligned+1 if navigation.dandelion_landmarks(shot) else 0
                    if aligned>=2:
                        confirmed=True
                        report(f"Поле по ориентирам • {name}")
                        break
                if not navigation.visible(shot,name):
                    raise RuntimeError(f"Не вижу цветы • {name}")
            if not confirmed:
                raise RuntimeError("Не удалось подтвердить название поля в уведомлении")
        elif not confirmed and navigation.builtin(name,item["route"]):
            for key in ["W","S","D","A"]:
                io.hold(key,.24,click=True)
                if navigation.pickup(io,frame,name,report):
                    break
            else:
                raise RuntimeError("Не удалось подтвердить название поля в уведомлении")
        steps=0
        def assist(lap,key):
            nonlocal steps,confirmed
            steps+=1
            # Pine notifications often appear several seconds after landing.
            if name==pine.NAME and not confirmed and (steps in (4,8,12,16) or steps%24==0):
                actual=navigation.field_notice(frame())
                if actual==name:
                    confirmed=True
                    report(f"Поле подтверждено • {name}")
                elif actual:
                    raise RuntimeError(f"В уведомлениях {actual}, ожидалось {name}. Остановка")
            if steps%4==1:
                if pine.hint(frame(),"idle"):
                    raise RuntimeError("Персонаж снова у улья. Сбор остановлен")
                if cfg.get("steer"):
                    navigation.correct(io,frame,name,report)
            if cfg.get("tokens") and (steps-1)%cfg.get("token_interval",2)==0:
                tokens.chase(io,frame,report)

        if item["sprinkler"]:
            io.hold(str(item["sprinkler"]),.15)
        if diag:
            diag.stage("Сбор")
        reason=gather(io,local,read,lambda: scheduler.scan(frame,True),assist)
        report(reason)
        if diag:
            diag.current["confirmed"] = bool(confirmed)
            # Recheck after the final step; a stale pre-flight balance never counts.
            if not diag.current["peak"]:
                read()
            if not diag.current["peak"]:
                raise RuntimeError("Не подтверждён сбор новой пыльцы")
        if (not pine.empty(frame()) if local["pine_mode"] else read()>.01):
            if not local["return_to_hive"]:
                report("Нет обратного пути • остановка на поле с сохранением пыльцы")
                return
            report("Возврат и конвертация")
            if diag:
                diag.stage("Возврат")
                diag.current["returning"] = True
            convert(io,local,frame,honey,report)
            if diag:
                return
        elif reason!="Задача в очереди":
            raise RuntimeError("Нет пыльцы. Проверьте путь и шкалу")
        if reason!="Задача в очереди":
            index+=1
            report(f"Цикл {index} завершён • продолжаю сбор")
