"""Графическая панель. Все операции Tk выполняются в главном потоке."""
import sys
from updater import DATA, VERSION, launch
import ctypes
ctypes.windll.user32.SetProcessDPIAware()
status = "Локальная версия"
if len(sys.argv)==1 and getattr(sys,"frozen",False):
    status = launch(download=False)

import json
import queue
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import ttk, messagebox, filedialog
from contextlib import ExitStack
from pathlib import Path

import cv2
import main
import natro_routes
import diagnostic_panel
import performance
from live import Live
import quest_panel, quests
from editor import Editor
from plans import validate
from isolated import Remote, Session, existing_session
import vision
import startup

ROOT = main.ROOT
CONFIG = DATA / "config.json"
PROJECT_URL = "https://github.com/adm02o5/nectar-macro"
from gather_panel import Gather
from guide import Guide
from onboarding import Tour
from theme import BG, PANEL, INK, SOFT, GOLD, LINE, GREEN, ERROR, style, action, brand, card, text


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Nectar Macro • Roblox")
        self.configure(bg=BG)
        self.minsize(960, 744)
        self.cfg = json.loads((CONFIG if CONFIG.exists() else ROOT / "config.default.json").read_text(encoding="utf-8"))
        self.session = None
        self.shutdown_pending = False
        self.io = None
        self.running_quests = False
        self.busy = self.closing = False
        self.cancel = threading.Event()
        self.events = queue.Queue()
        self.fields = {}
        self.status = tk.StringVar(value="Готов к запуску")
        self.percent = tk.StringVar(value="—")
        self.shadow_enabled = tk.BooleanVar(value=True)
        self.shadow_status = tk.StringVar(value="Новая нейронка: наблюдение после Старта. Движение — штатный макрос.")
        self.ready = tk.BooleanVar(value=self.cfg["calibrated"])
        style(self)
        self.geometry("1104x804")
        self.claimed = None
        self.session_speed = None
        self.join_pending = False
        self.slot_label = tk.StringVar()
        choice = self.cfg.get("hive", 2)
        self.fields["hive"] = tk.StringVar(value="Авто" if choice == "auto" else str(choice))

        header = tk.Frame(self,bg=BG)
        header.pack(fill="x",padx=16,pady=(12,10))
        brand(header)
        self.diagnostics = diagnostic_panel.Panel(self, CONFIG.parent / "diagnostics")
        self.diag_button = action(header, "Диагностика", self.diagnostics.show)
        self.diag_button.pack(side="right", padx=6)
        action(header,"Сохранить",self.save).pack(side="right")
        self.plan_btn = action(header,"Проверить план",lambda:self.editor.preview())
        self.plan_btn.pack(side="right",padx=6)

        command = card(self,pad=6)
        command.pack(fill="x",padx=16,pady=(0,8))
        self.start_btn = action(command,"Старт",lambda:self.start(False),primary=True)
        self.start_btn.pack(side="left",padx=(0,6))
        self.quest_btn = action(command,"Выполнять квесты",self.start_quests)
        self.quest_btn.pack(side="left",padx=(0,12))
        tk.Frame(command,bg=LINE,width=1).pack(side="left",fill="y",padx=(0,12))
        action(command,"Пауза  ·  F2",self.pause).pack(side="left",padx=(0,6))
        action(command,"Стоп  ·  F3",self.stop,danger=True).pack(side="left")
        keys = tk.Frame(command,bg=PANEL)
        keys.pack(side="right",padx=(10,4))
        text(keys,"Горячие клавиши",size=8).pack(anchor="e")
        text(keys,"F1  Продолжить    F2  Пауза    F3  Стоп",size=9,fg=INK).pack(anchor="e")

        tabs = self.tabs = ttk.Notebook(self,height=404)
        # Pack fixed-height live information first, so it cannot be pushed off-screen.
        self._log_console().pack(side="bottom",fill="x",padx=16,pady=(0,12))
        monitor = card(self,pad=7)
        monitor.pack(side="bottom",fill="x",padx=16,pady=(6,6))
        tabs.pack(fill="both",expand=True,padx=16)
        self.editor = Editor(tabs,self.cfg)
        form = tk.Frame(tabs,bg=BG,pady=8)
        tabs.add(form,text="Система")
        self.quests = quest_panel.Panel(self,tabs)
        self.live = Live(self,tabs)
        self.gather = Gather(self,tabs)
        for i,title in enumerate(["Сбор","Статус","Поля","Квесты и ИИ","События","Мобы","Диспенсеры","Бустеры","Кашпо","Система"]):
            tabs.tab(i,text=title)
        self.guide = Guide(self,tabs)
        action(header,"Обучение",lambda:tabs.select(self.guide.page)).pack(side="right")
        tabs.select(self.gather.page)
        self._system(form)
        self._monitor(monitor)
        threading.Thread(target=self.measure,daemon=True).start()
        self.write("Фон • не сворачивайте окно Roblox" if self.background.get() else "После «Старт» оставьте Roblox активным. После смены окна вернитесь в игру и нажмите F1.")
        self.write(f"Windows {VERSION} • {status}")
        self.tour=Tour(self,tabs)
        self.protocol("WM_DELETE_WINDOW", self.exit_app)
        self._poll_id = self.after(80,self.poll)

    def destroy(self):
        if (poll := getattr(self,"_poll_id",None)) is not None:
            self.after_cancel(poll)
            self._poll_id = None
        if (live := getattr(self,"live",None)) is not None:
            live.stop_polling()
        super().destroy()

    def _system(self, form):
        form.columnconfigure((0,1),weight=1,uniform="settings")
        text(form,"Настройки",size=19,bold=True,fg=INK).grid(row=0,column=0,columnspan=2,sticky="w",padx=2)
        text(form,"Распознавание, калибровка и управление макросом.").grid(
            row=1,column=0,columnspan=2,sticky="w",padx=2,pady=(2,8))

        profile = card(form,pad=12)
        profile.grid(row=2,column=0,sticky="nsew",padx=(0,6))
        text(profile,"Производительность",size=12,bold=True,fg=INK).pack(anchor="w")
        saved = self.cfg.get("performance","Auto")
        self.profile = tk.StringVar(value=saved if saved in performance.MODES else "Auto")
        self.auto_profile = "Lite"
        self.preview_delay = .8
        self.machine = tk.StringVar(value="Проверяю скорость обработки кадров…")
        self.profile_picker = ttk.Combobox(profile,textvariable=self.profile,values=performance.MODES,
                                          state="readonly",width=16,style="Compact.TCombobox")
        text(profile,"Частота распознавания и предпросмотра").pack(anchor="w",pady=(8,4))
        self.profile_picker.pack(anchor="w")
        description = text(profile,variable=self.machine,wraplength=350)
        description.pack(fill="x",pady=(8,0))
        profile.bind("<Configure>",lambda e:description.configure(wraplength=max(160,e.width-26)))

        calibration = card(form,pad=12)
        calibration.grid(row=2,column=1,sticky="nsew",padx=(6,0))
        text(calibration,"Калибровка",size=12,bold=True,fg=INK).pack(anchor="w")
        self.fields["bar"] = tk.StringVar(value=", ".join(map(str,self.cfg["bar"])))
        text(calibration,"Шкала рюкзака · x, y, ширина, высота").pack(anchor="w",pady=(8,4))
        ttk.Entry(calibration,textvariable=self.fields["bar"],width=25,style="Compact.TEntry").pack(fill="x")
        tk.Checkbutton(calibration,text="Маршрут и распознавание проверены",variable=self.ready,
                       bg=PANEL,fg=INK,selectcolor=BG,activebackground=PANEL,
                       activeforeground=GOLD).pack(anchor="w",pady=5)
        tools = tk.Frame(calibration,bg=PANEL)
        tools.pack(fill="x")
        self.inspect = action(tools,"Проверить шкалу",lambda:self.start(True))
        self.inspect.pack(side="left",padx=(0,6))
        self.template = action(tools,"Шаблон Make Honey…",self.choose)
        self.template.pack(side="left")

        keyboard = card(form,pad=12)
        keyboard.grid(row=3,column=0,sticky="nsew",padx=(0,6),pady=(8,0))
        text(keyboard,"Режим Roblox",size=12,bold=True,fg=INK).pack(anchor="w")
        self.background = tk.BooleanVar(value=self.cfg.get("background",False))
        self.hide_game = tk.BooleanVar(value=self.cfg.get("hide_game",False))
        tk.Checkbutton(keyboard,text="Фоновый режим Windows 11 (экспериментальный)",
                       variable=self.background,command=lambda:self.hide_game.set(False) if not self.background.get() else None,
                       bg=PANEL,fg=INK,selectcolor=BG,activebackground=PANEL,activeforeground=GOLD).pack(anchor="w")
        tk.Checkbutton(keyboard,text="Скрыть Roblox до остановки",
                       variable=self.hide_game,command=lambda:self.background.set(True) if self.hide_game.get() else None,
                       bg=PANEL,fg=INK,selectcolor=BG,activebackground=PANEL,activeforeground=GOLD).pack(anchor="w")
        project = card(form,pad=12)
        project.grid(row=3,column=1,sticky="nsew",padx=(6,0),pady=(8,0))
        project_info = tk.Frame(project,bg=PANEL)
        project_info.pack(side="left",fill="x",expand=True)
        text(project_info,"О проекте",size=12,bold=True,fg=INK).pack(anchor="w")
        text(project_info,"adm02o5/nectar-macro",size=9).pack(anchor="w",pady=(4,0))
        self.github_btn = action(project,"Открыть GitHub ↗",self._open_project)
        self.github_btn.pack(side="right",padx=(8,0))

        self.hive_note = text(form,"Ульи считаются слева направо, если смотреть на соты. В режиме «Авто» первым проверяется № 4.",size=9)
        self.hive_note.grid(row=4,column=0,columnspan=2,sticky="w",padx=2,pady=(8,0))

    def _open_project(self):
        try:
            if webbrowser.open(PROJECT_URL,new=2):
                return
        except (webbrowser.Error,OSError):
            pass
        messagebox.showinfo("GitHub",PROJECT_URL,parent=self)

    def _monitor(self, parent):
        parent.columnconfigure(1,weight=1)
        run = tk.Frame(parent,bg=PANEL)
        run.grid(row=0,column=0,sticky="w",padx=(0,16))
        text(run,"Состояние макроса",size=8).pack(anchor="w")
        state = text(run,variable=self.status,size=10,bold=True,fg=INK,width=20)
        state.pack(anchor="w")
        def paint_state(*_):
            value = self.status.get()
            state.configure(fg=GREEN if value in ("Работает","Выполняю квесты") else
                            ERROR if value == "Остановка" else GOLD if value == "Ожидание F1" else INK)
        self.status.trace_add("write",paint_state)

        bag = tk.Frame(parent,bg=PANEL)
        bag.grid(row=0,column=1,sticky="ew",padx=(0,16))
        values = tk.Frame(bag,bg=PANEL)
        values.pack(fill="x")
        text(values,"Рюкзак",size=8).pack(side="left")
        text(values,variable=self.percent,size=9,bold=True,fg=INK).pack(side="right")
        self.bar = ttk.Progressbar(bag,maximum=100)
        self.bar.pack(fill="x",pady=(4,0))

        game = tk.Frame(parent,bg=PANEL)
        game.grid(row=0,column=2,sticky="e")
        feed = tk.Frame(game,bg=PANEL)
        feed.pack(side="left",padx=(0,10))
        text(feed,"Игровой экран",size=8).pack(anchor="w")
        text(feed,variable=self.live.note,size=9,fg=INK,width=25).pack(anchor="w")
        self.view_btn = action(game,"Просмотр игры",lambda:self.tabs.select(self.live.page))
        self.view_btn.pack(side="left",padx=(0,6))
        shadow = tk.Frame(parent,bg=PANEL)
        shadow.grid(row=1,column=0,columnspan=3,sticky="ew",pady=(5,0))
        self.shadow_box = ttk.Checkbutton(shadow,text="Новый NectarAI · наблюдение",variable=self.shadow_enabled)
        self.shadow_box.pack(side="left",padx=(0,8))
        text(shadow,variable=self.shadow_status,fg=GOLD,size=9,wraplength=800).pack(side="left",fill="x",expand=True)

    def _log_console(self):
        box = card(self,pad=6)
        caption = tk.Frame(box,bg=PANEL)
        caption.pack(fill="x",padx=4,pady=(0,4))
        text(caption,"Журнал сеанса",size=9,bold=True,fg=INK).pack(side="left")
        text(caption,"Новые события внизу",size=8).pack(side="right")
        self.log = tk.Text(box,height=2,bg=BG,fg=INK,relief="flat",padx=8,pady=4,
                           state="disabled",wrap="word",font="Inter 9")
        scroll = ttk.Scrollbar(box,command=self.log.yview)
        scroll.pack(side="right",fill="y")
        self.log.configure(yscrollcommand=scroll.set)
        self.log.pack(fill="x")
        self.log.tag_configure("time",foreground=SOFT)
        self.log.tag_configure("error",foreground=ERROR)
        return box

    def write(self, text):
        if text.startswith("NectarAI SHADOW • "):
            self.shadow_status.set(text.removeprefix("NectarAI SHADOW • "))
            return
        if text.startswith(("Не удалось прочитать рюкзак","Ошибка • Рюкзак","Старт •")):
            self.percent.set("—")
            self.bar["value"]=0
        if text.startswith("Рюкзак ") and text.endswith("%"):
            self.percent.set(text.split()[1])
            self.bar["value"] = float(self.percent.get().rstrip("%"))
            return
        if text.startswith(("Старт", "Скорость", "Улей", "Поле", "Пушка", "Возврат",
                            "Пешком", "Ищу", "Вижу", "Нет движения", "Ошибка", "Цикл", "Шкала", "Лимит", "Порог заполнения", "Задача в очереди", "Проверяю интерфейс", "Интерфейс Bee Swarm", "Пауза •")) or "с • Кадр получен:" in text or "с • Захват Roblox:" in text:
            try:
                trace = DATA / "route.log"
                if trace.exists() and trace.stat().st_size > 256000:
                    trace.replace(DATA / "route.previous.log")
                with trace.open("a", encoding="utf-8") as out:
                    print(time.strftime("%Y-%m-%d %H:%M:%S"), text, file=out)
            except OSError:
                pass  # Diagnostics must not interrupt the stop button.
        self.log.configure(state="normal")
        self.log.insert("end",time.strftime("%H:%M:%S   "),"time")
        tag = "error" if text.startswith(("Ошибка","Не удалось","Нет движения")) else ()
        self.log.insert("end",text+"\n",tag)
        if int(self.log.index("end").split(".")[0]) > 300:
            self.log.delete("1.0", "2.0")
        self.log.see("end")
        self.log.configure(state="disabled")

    def save(self):
        try:
            plan = self.editor.snapshot()
            cfg = {**self.cfg, **{k: v.get().strip() for k, v in self.fields.items()}}
            cfg["speed"] = cfg["base_speed"]
            cfg["step"] = float(str(cfg["step"]).replace(",", "."))
            if not 0 < cfg["step"] <= 10:
                raise ValueError("Проверьте длину шага")
            cfg["bar"] = list(map(int, cfg["bar"].split(",")))
            x, y, w, h = cfg["bar"]
            if min(x, y) < 0 or min(w, h) <= 0:
                raise ValueError("Проверьте область шкалы")
            cfg.update(self.quests.settings())
            cfg["hide_game"]=self.hide_game.get()
            cfg["background"]=self.background.get() or cfg["hide_game"]
            cfg["performance"]=self.profile.get()
            cfg["auto_speed"]=True
            cfg["route_mode"]=self.gather.route_mode.get()
            cfg["route_bees"]=int(self.gather.bees.get())
            cfg["hive"]=startup.preference(cfg["hive"])
            cfg["output"] = ""
            cfg["calibrated"] = self.ready.get()
            temp = CONFIG.with_suffix(".tmp")
            temp.write_text(json.dumps(cfg, indent=2, ensure_ascii=True))
            temp.replace(CONFIG)
            self.editor.save(plan)
            self.cfg = cfg
            self.write("Настройки сохранены. Изменения действуют со следующего запуска.")
            return {**cfg,"plan":plan}
        except (ValueError, OSError) as exc:
            messagebox.showerror("Настройки", str(exc))

    def choose(self):
        path = filedialog.askopenfilename(filetypes=[("PNG", "*.png")])
        if path:
            img = cv2.imread(path)
            if img is None or img.std(axis=(0, 1)).max() < 5 or not cv2.imwrite(str(DATA / "make_honey.png"), img):
                return messagebox.showerror("Шаблон", "Выберите контрастное изображение подсказки")
            self.write("Шаблон Make Honey сохранён.")

    def start_quests(self):
        self.start(False, quest_run=True)

    def start(self, inspect, quest_run=False, diagnostic=None):
        if self.tour.active:
            return
        if inspect and not (self.session and self.session.ready):
            return self.write("Проверка доступна после запуска игры кнопкой «Старт».")
        if self.busy:
            return
        if inspect == "quest-new" and not self.quests.status()[0]:
            return
        cfg = self.save()
        if not cfg:
            return
        try:
            cfg = natro_routes.prepare(cfg)
        except (ValueError, OSError) as exc:
            return messagebox.showerror("Маршруты", str(exc))
        if inspect == "quest-new":
            # For this operation only. Never drive the canned approach from the wrong hive.
            raw = cfg["npc_routes"].get(cfg["npc"],"")
            cfg = {**cfg,"npc_path":quest_panel.built_in_path(cfg["npc"],raw,self.claimed,self.join_pending)}
        if inspect in ("quest-new","talk"):
            cfg = {**cfg,"hive":None if self.join_pending else self.claimed}
        # Override only this run. Keep the saved Start preference untouched.
        if quest_run:
            cfg = {**cfg, "quest_mode": True}
        if not inspect and self.session and not self.join_pending and self.claimed is not None:
            cfg["hive"] = self.claimed
        if cfg["hive"] == "auto" and not inspect and self.session and not self.join_pending:
            if self.claimed is None:
                return self.write("Номер текущего улья неизвестен. Укажите его вручную или начните новую сессию с «Авто».")
            cfg["hive"] = self.claimed
        if not inspect:
            try:
                if diagnostic is not None:
                    cfg = self.diagnostics.configure(cfg, diagnostic)
                validate(cfg["plan"])
            except ValueError as exc:
                return messagebox.showerror("План",str(exc))
        if not inspect and not cfg["calibrated"]:
            return self.write("Сначала проверьте шкалу и маршруты, затем подтвердите на вкладке «Система».")
        if inspect=="talk" and not cfg["npc_path"]:
            self.write("Без маршрута • проверю подсказку рядом с персонажем")
        if diagnostic is not None:
            try:
                self.diagnostics.begin(cfg, diagnostic)
            except OSError as exc:
                return messagebox.showerror("Диагностика",str(exc))
        # Observer switch is per-run only: it is not saved in the player config.
        cfg = {**cfg, "_shadow_enabled": bool(self.shadow_enabled.get()) and not inspect}
        self.shadow_status.set("Ожидаю уже захваченный кадр • не управляет движением" if cfg["_shadow_enabled"] else "Новая нейронка выключена")
        self.shadow_box.configure(state="disabled")
        self.cancel.clear()
        self.running_quests = not inspect and cfg.get("quest_mode",False)
        self.busy = True
        self.diagnostics.refresh()
        self.percent.set("—")
        self.bar["value"] = 0
        for b in (self.start_btn, self.quest_btn, self.inspect, self.template):
            b.configure(state="disabled")
        self.quests.refresh_actions()
        self.status.set("Проверка" if inspect else "Подготовка")
        message = {"scan":"Чтение журнала","talk":"Проверка NPC","quest-new":"Проверка диалога с "+cfg["npc"]}
        self.write(message.get(inspect,"Через 4 с сохранится screen.png." if inspect else "Старт • F2 пауза, F3 стоп"))
        if self.running_quests:
            self.write("Квесты • проверю журнал и выберу цель на полях из очереди.")
        threading.Thread(target=self.worker, args=(cfg, inspect), daemon=True).start()

    def measure(self):
        try:
            self.events.put(("profile",*performance.benchmark()))
        except Exception as exc:
            self.events.put(f"Auto • резервный режим Lite • {exc}")

    def worker(self, cfg, inspect):
        series = cfg.get("_series")
        reason = "Остановка пользователем"
        try:
            if inspect is True:
                if self.cancel.wait(4):
                    return
                shot = vision.capture("", self.session.env)
                if not cv2.imwrite(str(DATA / "screen.png"), shot):
                    raise OSError("Ошибка записи screen.png")
                self.events.put(f"Рюкзак {vision.fill(shot, cfg):.1%}")
                self.events.put("Измерение завершено.")
                return
            mode=cfg["performance"]
            if mode=="Auto":mode=self.auto_profile
            threads,cfg["token_interval"],self.preview_delay=performance.PROFILES[mode]
            cv2.setNumThreads(threads)
            self.events.put(f"Nectar AI • {mode} • проверка токенов каждые {cfg['token_interval']} шагов")
            template = DATA / "make_honey.png"
            honey = cv2.imread(str(template if template.exists() else ROOT / "honey.default.png"))
            if not inspect and (honey is None or honey.std(axis=(0, 1)).max() < 5):
                raise ValueError("Выберите шаблон Make Honey")

            fresh = self.session is None or not self.session.ready
            if fresh:
                if self.cancel.is_set():
                    return
                self.events.put("Запускаю Bee Swarm…")
                self.session = Session()
                try:
                    self.session.start(self.cancel)
                    self.join_pending = True
                except Exception:
                    self.session.close()
                    self.session = None
                    raise
                if self.cancel.is_set():
                    return
            self.session.background = cfg["background"]
            if cfg["hide_game"]:
                self.session.hide()
                self.events.put("Roblox скрыт • проверяю кадры. Стоп или F3 вернёт окно")
            elif self.session.background:
                if self.session.send_behind():
                    self.events.put("Фон • Roblox отправлен за другие окна. Не сворачивайте игру.")
                else:
                    self.events.put("Фон • переключитесь в браузер, не сворачивая Roblox")
            with ExitStack() as stack:
                io = Remote(cfg["keyboard"], stack, self.session, self.events.put)
                self.io = io
                if self.cancel.is_set():
                    return
                if cfg["hide_game"] and (inspect or not self.join_pending):
                    vision.check_game(self.session.capture())
                    startup.verify_hidden(io,self.session.capture,self.events.put)
                if not inspect and not self.join_pending:
                    if cfg.get("auto_speed") and self.session_speed is not None:
                        cfg["speed"]=self.session_speed
                        self.events.put(f"Скорость • ≈ {self.session_speed:g} по движению")
                    else:
                        self.events.put(f"Скорость • {cfg['speed']:g} по базовому маршруту")
                if self.join_pending and not inspect:
                    slot = startup.claim(io, cfg, lambda: vision.capture("", self.session.env),
                                         self.events.put)
                    if cfg.get("measured_speed") is not None:
                        self.session_speed = cfg["measured_speed"]
                        self.session.address.with_name("walk-speed").write_text(str(self.session_speed))
                    if slot is None and series:
                        raise RuntimeError("Не подтверждён номер улья")
                    if slot is None:
                        return self.events.put("У своего улья выберите его номер вместо «Авто» и нажмите «Старт».")
                    self.session.address.with_name("claimed-slot").write_text(str(slot))
                    self.events.put(("hive",slot))
                    cfg["hive"] = slot
                    cfg["_fresh_claim"] = cfg.pop("_just_claimed",False)
                    self.join_pending = False
                io.hold("", 1)
                def frame():
                    io.wait()
                    return vision.check_game(vision.capture("",self.session.env))
                if inspect=="scan":
                    quests.scan(io,frame,self.events.put)
                elif inspect in ("talk","quest-new"):
                    quests.visit(io,cfg,frame,self.events.put)
                    if inspect=="quest-new" and not self.cancel.is_set():
                        self.events.put("Сверьте журнал: выдача нового квеста автоматически не подтверждается.")
                elif series:
                    series.run(io, cfg, honey, self.session.env)
                else:
                    main.run(io, cfg, honey, self.events.put, self.session.env)
        except Exception as exc:
            reason = f"Ошибка • {exc}"
            self.events.put(reason)
        finally:
            if series and series.data["status"] not in ("Завершено", "Остановлено"):
                try:
                    series.close(getattr(self.io, "stop_reason", "") or reason)
                except OSError as exc:
                    self.events.put(f"Ошибка записи отчёта • {exc}")
            if self.session and self.session.hidden:
                try:
                    self.session.restore()
                    self.events.put("Окно Roblox возвращено")
                except Exception as exc:
                    self.events.put(f"Не удалось показать Roblox • {exc}")
            self.io = None
            self.events.put(None)

    def pause(self):
        io = self.io
        if io:
            io.pause()

    def stop(self):
        self.cancel.set()
        io = self.io
        if io:
            io.stop()

    def exit_app(self):
        self.closing = True
        self.stop()

    def poll(self):
        self._poll_id = None
        while not self.events.empty():
            item = self.events.get()
            if isinstance(item,tuple) and item[0]=="profile":
                _,self.auto_profile,description,ms=item
                self.machine.set(f"{description}\nAuto → {self.auto_profile}  ·  Тест кадра {ms:.1f} мс  ·  Профиль применяется при старте")
            elif isinstance(item, tuple) and item[0]=="hive":
                self.claimed = item[1]
                self.slot_label.set(f"  Сейчас №{self.claimed}")
                if self.fields["hive"].get() != "Авто":
                    self.fields["hive"].set(str(item[1]))
                self.write("Улей готов. Начинаю сбор.")
            elif isinstance(item, tuple) and item[0]=="diagnostic":
                self.diagnostics.refresh(item[1])
            elif isinstance(item, tuple) and item[0]=="replayed":
                self.diagnostics.replaying = False
                self.diagnostics.refresh()
                self.diagnostics.hint.set(item[1])
            elif item is None:
                self.quests.reload()
                self.busy = False
                self.shadow_box.configure(state="normal")
                self.shadow_status.set("Новая нейронка: наблюдение после Старта. Движение — штатный макрос.")
                self.diagnostics.refresh()
                self.status.set("Готов к запуску")
                for b in (self.start_btn, self.quest_btn, self.inspect, self.template):
                    b.configure(state="normal")
            else:
                self.write(item)
        io = self.io
        if io:
            state = "Остановка" if io.done else ("Выполняю квесты" if self.running_quests else "Работает") if io.active.is_set() else "Ожидание F1"
            if self.status.get() != state:
                self.status.set(state)
        self.quests.refresh_actions()
        if self.closing and not self.busy:
            if self.session:
                self.session.close()
            self.destroy()
        else:
            self._poll_id = self.after(80,self.poll)


def run():
    if "--self-test" in sys.argv:
        import traceback
        try:
            a = App()
            a.update()
            assert a.quests and a.gather and a.live
            assert quest_panel.load_portrait(a,"Black Bear") is not None
            assert quests.black_route(6)[1]==["D",1.68]
            assert a.hide_game.get() is not None
            # Both frozen packaging modes exercise the same pure advisory path with no Roblox.
            import shadow_advisory
            import nectarai
            import numpy as np
            assert a.shadow_enabled.get() and a.shadow_box.winfo_exists()
            assert set(nectarai.score(np.zeros((1040,1280,3), np.uint8))) == {"pine", "row", "occlusion"}
            assert shadow_advisory.smoke()
            # Exercise packaged data and both route modes without opening Roblox.
            assert len(natro_routes.catalog()) == 91
            assert (ROOT/"natro"/"LICENSE.md").is_file()
            assert (ROOT/"natro"/"NOTICE.md").is_file()
            a.diagnostics.show()
            original_mode = a.gather.route_mode.get()
            for mode in natro_routes.MODES[1:]:
                a.gather.route_mode.set(mode)
                a.update()
                assert "Black Bear" in a.diagnostics.destinations["values"]
                cfg = dict(hive=2,speed=28,route_mode=mode,route_bees=25)
                assert natro_routes.timeline("gtf-pinetree", cfg)
                assert natro_routes.timeline("wf-pinetree", cfg)
            a.gather.route_mode.set(original_mode)
            a.diagnostics.window.withdraw()
            a.tour.begin()
            a.update()
            import background
            assert background.capture(a.winfo_id()).shape == (1040,1280,3)
            background.send(a.winfo_id(),87,False)
            a.save()
            assert CONFIG.exists()
            import numpy as np
            quests.ocr(np.full((80,200),255,np.uint8))
            a.destroy()
            Path("smoke.ok").touch()
        except BaseException:
            Path("smoke.txt").write_text(traceback.format_exc(),encoding="utf-8")
            sys.exit(1)
    else:
        app=App()
        def check_updates():
            app.events.put(launch(start=False))
        if DATA.name!="NectarMacro":
            app.write(f"Папка настроек недоступна. Использую отдельный профиль {DATA}")
        app.after(800,lambda:threading.Thread(target=check_updates,daemon=True).start())
        app.mainloop()


if __name__=="__main__":
    run()
