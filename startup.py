"""Fresh Bee Swarm join only. The spawn pad faces hive 4 at 1280×1040."""
import struct
import cv2
import movespeed
import pine
import vision


def preference(value):
    return "auto" if value in ("auto", "Авто") else int(value)


def slots(preferred):
    preferred = preference(preferred)
    if preferred == "auto":
        # Spawn faces 4. Finish the short side before walking left.
        return [4, 5, 6, 3, 2, 1]
    if preferred not in range(1, 7):
        raise ValueError("Номер улья должен быть от 1 до 6")
    # Check the shorter side first, then cross the row at most once.
    step = -1 if preferred <= 3 else 1
    return [preferred] + [n for direction in (step, -step)
                          for n in range(preferred+direction, 0 if direction < 0 else 7, direction)]


def spawn(frame):
    # At maximum zoom the white plates lie on the same scanline.
    # Require the starting pad and two neighbours, even with one occluded.
    centers = movespeed.plates(frame)
    hits = [any(abs(x-target)<55 for x in centers) for target in (165,400,640,875,1105)]
    if hits[2] and sum(hits)>=3:
        return True
    # At night the lower halves of the discs fall below the normal threshold.
    # Require four separate, aligned tops at the expected pitch before moving.
    mask=cv2.inRange(frame[376:427],(178,)*3,(255,)*3)
    boxes=sorted(cv2.boundingRect(c) for c in cv2.findContours(
        mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0])
    discs=[(x+w/2,y+h/2) for x,y,w,h in boxes
           if 89<=w<=154 and 16<=h<=36 and 2<=y<=13 and
           mask[y:y+h,x:x+w].mean()>115]
    for i in range(len(discs)-3):
        group=discs[i:i+4]
        if (any(abs(x-640)<26 for x,y in group)
                and max(y for x,y in group)-min(y for x,y in group)<5
                and all(215<b[0]-a[0]<255 for a,b in zip(group,group[1:]))):
            return True
    return False


def claim(io, cfg, capture, report):
    order = slots(cfg["hive"])
    scale = 28 / float(cfg["speed"])
    if not .4 <= scale <= 2:
        raise ValueError("Некорректная базовая скорость маршрута")
    report("Проверяю интерфейс Bee Swarm…")
    for _ in range(180):
        io.hold("", .5)
        try:
            frame = capture()
        except RuntimeError as exc:
            if _ == 0 or _ % 20 == 0:
                report(f"Захват Roblox • {exc}")
            if _ >= 12 or (cfg.get("hide_game") and io.session.pending is not None and io.session.pending.is_alive()):
                raise
            continue
        try:
            frame = vision.check_game(frame)
        except RuntimeError as exc:
            if _ in (4, 30, 90):
                report(f"Кадр получен • {exc}")
            continue
        if cfg.get("hide_game"):
            verify_hidden(io,capture,report)
        if pine.hint(frame,"idle") or pine.hint(frame,"honey"):
            report("Персонаж уже у своего улья")
            return None if preference(cfg["hive"]) == "auto" else preference(cfg["hive"])
        report("Интерфейс Bee Swarm распознан")
        break
    else:
        raise RuntimeError("Не вижу Honey и Pollen. Выберите английский интерфейс и обычное окно Roblox")
    io.hold("", 3)
    def shot():
        io.wait()
        return vision.check_game(capture())
    shot()
    if cfg.get("background") and not cfg.get("hide_game"):
        report("Проверка фона • переключитесь в браузер в течение 30 секунд")
        for _ in range(60):
            if not io.session.focused():
                break
            io.hold("",.5)
        else:
            raise RuntimeError("Для проверки нужно переключиться в браузер")
    for _ in range(12):
        io.wait()
        io.pointer(640,520,16)
        io.hold("",.07)
    for _ in range(16):
        io.hold("",.5)
        if spawn(shot()):
            break
    else:
        raise RuntimeError("Не вижу стартовую площадку и ряд ульев. Выберите улей вручную")
    if cfg.get("auto_speed"):
        report("Измеряю скорость на стартовой площадке…")
        calibration=[]
        def calibration_shot():
            image=shot()
            if len(calibration)<3:
                calibration.append(image)
            return image
        measured = movespeed.calibrate(io,calibration_shot)
        checks=[shot()]
        if not spawn(checks[-1]):
            # Retain the existing stationary sequence; the stock guard takes precedence.
            for _ in range(3):
                io.hold("", .30)
                checks.append(shot())
                if spawn(checks[-1]):
                    report("Стартовая площадка снова видна")
                    break
            else:
                from startup_split import verified_split_center
                if not verified_split_center(calibration,checks,measured):
                    raise RuntimeError("После измерения не вижу стартовую площадку. Движение остановлено")
                report("Стартовая площадка подтверждена: один разрыв, те же соседние метки")
        if cfg.get("background"):
            if measured is None or io.session.focused():
                raise RuntimeError("Движение в фоне не подтверждено. Отключите фоновый режим.")
            report("Движение в фоне подтверждено")
        if measured is not None:
            cfg["speed"]=measured
            cfg["measured_speed"]=measured
            scale = movespeed.REFERENCE_SPEED / measured
            report(f"Скорость • ≈ {measured:g} по движению")
        else:
            report(f"Скорость • {cfg['speed']:g} по базовому маршруту, замер ненадёжен")
    cfg["_just_claimed"]=True
    current = 4
    for index, slot in enumerate(order):
        report(f"Проверяю улей №{slot}")
        shot()
        delta = slot-current
        if delta:
            io.hold("D" if delta>0 else "A", movespeed.SECONDS_PER_HIVE*abs(delta)*scale)
        if not index:
            io.hold("W", 2.27*scale)
        current = slot
        io.hold("",.65)
        if try_claim(io,shot,slot,report):
            return slot

    # Last nominal stop is at one end. Sweep back in small increments.
    return rescan(io,shot,current,scale,report)


def try_claim(io,shot,slot,report):
    if not pine.hint(shot(),"claim"):
        return False
    io.hold("",.25)
    if not pine.hint(shot(),"claim"):
        return False
    io.hold("E",.12)
    # A new hive may immediately start processing pollen from the last session.
    # Wait without pressing E again. Only the normal own-hive prompt can succeed.
    for attempt in range(180):
        io.hold("",.4)
        f=shot()
        if pine.hint(f,"idle") or pine.hint(f,"honey"):
            report(f"Улей занят персонажем • расчётный номер {slot}")
            return True
        if attempt==29:
            if not pine.hint(f,"stop") or pine.empty(f):
                break
            report("Жду завершения переработки у нового улья • без движения")
    raise RuntimeError("Нажал E, но игра не подтвердила выбор улья")


def rescan(io,shot,edge,scale,report):
    report("Повторный поиск • проверяю подсказку на каждом коротком шаге")
    direction=1 if edge==1 else -1
    key="D" if direction==1 else "A"
    for i in range(1,25):
        io.hold(key,.32*scale)
        io.hold("",.25)
        slot=max(1,min(6,edge+direction*round(i*.32/movespeed.SECONDS_PER_HIVE)))
        if try_claim(io,shot,slot,report):
            return slot
    raise RuntimeError("Не вижу Claim Hive. Проверьте положение на площадке и язык игры")

def verify_hidden(io,capture,report):
    first=io.session.changed_at
    for _ in range(12):
        io.hold("",.35)
        vision.check_game(capture())
        if io.session.changed_at>first:
            report("Скрытое окно передаёт свежие кадры")
            return
    raise RuntimeError("Игра замерла после скрытия. Отключите скрытие Roblox")
