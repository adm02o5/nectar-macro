"""Fresh Bee Swarm join only. The spawn pad faces hive 4 at 1280×1040."""
import struct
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
    return hits[2] and sum(hits)>=3


def claim(io, cfg, capture, report):
    order = slots(cfg["hive"])
    scale = 28 / float(cfg["speed"])
    if not .4 <= scale <= 2:
        raise ValueError("Некорректная базовая скорость маршрута")
    report("Жду загрузки Bee Swarm Simulator…")
    for _ in range(180):
        io.hold("", .5)
        try:
            frame = vision.check_game(capture())
        except RuntimeError:
            continue
        if pine.hint(frame,"idle") or pine.hint(frame,"honey"):
            report("Персонаж уже у своего улья")
            return
        break
    else:
        raise RuntimeError("Bee Swarm не загрузился. Проверьте вход в Roblox Player")
    io.hold("", 3)
    def shot():
        io.wait()
        return vision.check_game(capture())
    shot()
    if cfg.get("background"):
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
        measured = movespeed.calibrate(io,shot)
        if not spawn(shot()):
            raise RuntimeError("После измерения не вижу стартовую площадку. Движение остановлено")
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
        if not pine.hint(shot(),"claim"):
            continue
        io.hold("",.25)
        if not pine.hint(shot(),"claim"):
            continue
        io.hold("E",.12)
        for _ in range(30):
            io.hold("",.4)
            f=shot()
            if pine.hint(f,"idle") or pine.hint(f,"honey"):
                report(f"Улей занят персонажем • расчётный номер {slot}")
                return slot
        raise RuntimeError("Нажал E, но игра не подтвердила выбор улья")
    raise RuntimeError("Не нашёл свободный улей. Проверьте позицию персонажа")
