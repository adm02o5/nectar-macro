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
from tkinter import ttk, messagebox, filedialog
from contextlib import ExitStack
from pathlib import Path

import cv2
import main
import performance
from live import Live
import quest_panel, quests
from editor import Editor
from plans import validate
from isolated import Remote, Session, existing_session
import vision
import startup
from tasks.routes import PATTERNS

ROOT = main.ROOT
CONFIG = DATA / "config.json"
from gather_panel import Gather
from guide import Guide
from onboarding import Tour
from theme import BLUE, BG, PANEL, INK, SOFT, GOLD, MINT, PURPLE, style, button, brand, underline


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Nectar Macro • Roblox")
        self.configure(bg=BG)
        self.minsize(960, 744)
        self.cfg = json.loads((CONFIG if CONFIG.exists() else ROOT / "config.default.json").read_text(encoding="utf-8"))
        self.session = None
        self.io = None
        self.running_quests = False
        self.busy = self.closing = False
        self.cancel = threading.Event()
        self.events = queue.Queue()
        self.fields = {}
        self.status = tk.StringVar(value="Готов к запуску")
        self.percent = tk.StringVar(value="—")
        self.ready = tk.BooleanVar(value=self.cfg["calibrated"])
        style(self)
        self.geometry("1104x804")
        def row(color=PANEL):
            box = tk.Frame(self, bg=color, padx=8, pady=4)
            box.pack(fill="x", padx=16, pady=4)
            return box

        top = row(BG)
        brand(top)
        button(top,"Сохранить",self.save).pack_configure(side="right",padx=0)
        self.plan_btn=button(top,"Проверить план",lambda:self.editor.preview())
        self.plan_btn.pack_configure(side="right")
        self.claimed = None
        self.session_speed = None
        self.join_pending = False
        self.slot_label = tk.StringVar()
        choice = self.cfg.get("hive", 2)
        self.fields["hive"]=tk.StringVar(value="Авто" if choice=="auto" else str(choice))
        tabs=ttk.Notebook(self,height=416)
        tabs.pack(fill="both",expand=True,padx=16,pady=4)
        self.editor=Editor(tabs,self.cfg)
        form=tk.Frame(tabs,bg=PANEL,padx=16,pady=16)
        tabs.add(form,text="Система")
        self.quests=quest_panel.Panel(self,tabs)
        self.live = Live(self,tabs)
        self.gather=Gather(self,tabs)
        for i,title in enumerate(["Сбор","Статус","Поля","Квесты и ИИ","События","Мобы","Диспенсеры","Бустеры","Кашпо","Система"]):
            tabs.tab(i,text=title)
        self.guide=Guide(self,tabs)
        button(top,"Обучение",lambda:tabs.select(self.guide.page)).pack_configure(side="right")
        tabs.select(self.gather.page)
        underline(tabs)
        form.columnconfigure(1, weight=1)
        devices = ["Windows"]
        self.cfg["keyboard"] = "Windows"
        for i, (key, label) in enumerate([
            ("keyboard", "Клавиатура"), 
            ("bar", "Шкала · x, y, ширина, высота")]):
            tk.Label(form, text=label, bg=PANEL, fg=SOFT).grid(row=i, column=0, sticky="w", padx=(0, 18))
            value = self.cfg[key]
            var = self.fields[key] = tk.StringVar(value=", ".join(map(str, value)) if key == "bar" else value)
            if key in ("keyboard", "pattern"):
                widget = ttk.Combobox(form, textvariable=var, values=devices if key == "keyboard" else list(PATTERNS),
                                      state="readonly")
            else:
                widget = tk.Entry(form, textvariable=var, bg=BG, fg=INK, insertbackground=GOLD, relief="flat")
            widget.grid(row=i, column=1, sticky="ew", pady=3, ipady=3)
        saved=self.cfg.get("performance","Auto")
        self.profile=tk.StringVar(value=saved if saved in performance.MODES else "Auto")
        self.auto_profile="Lite"
        self.preview_delay=.8
        self.machine=tk.StringVar(value="Проверяю скорость обработки кадров…")
        tk.Label(form,text="Nectar AI",bg=PANEL,fg=INK).grid(row=2,column=0,sticky="w")
        ttk.Combobox(form,textvariable=self.profile,values=performance.MODES,state="readonly",
                     width=18).grid(row=2,column=1,sticky="w",pady=8)
        tk.Label(form,textvariable=self.machine,bg=PANEL,fg=SOFT,justify="left",
                 wraplength=800).grid(row=3,column=0,columnspan=2,sticky="w",pady=4)
        threading.Thread(target=self.measure,daemon=True).start()
        tk.Checkbutton(form, text="Маршрут и распознавание проверены", variable=self.ready,
                       bg=PANEL, fg=INK, selectcolor=BG, activebackground=PANEL,
                       activeforeground=GOLD).grid(row=6, column=1, sticky="w")
        tk.Label(form,text="Ульи считаются слева направо, если смотреть на соты. В режиме «Авто» первым проверяется № 4.\nМаршрут Pine Tree проверен от № 2. Для остальных ульев время рассчитано приблизительно.",
                 justify="left",bg=PANEL,fg=SOFT).grid(row=7,column=0,columnspan=2,sticky="w",pady=12)
        self.background = tk.BooleanVar(value=self.cfg.get("background",False))
        tk.Checkbutton(form,text="Фоновый режим Windows 11 • экспериментальный",
                       variable=self.background,command=lambda:self.hide_game.set(False) if not self.background.get() else None,bg=PANEL,fg=INK,selectcolor=BG,
                       activebackground=PANEL,activeforeground=GOLD).grid(row=4,column=0,columnspan=2,sticky="w")
        self.hide_game=tk.BooleanVar(value=self.cfg.get("hide_game",False))
        tk.Checkbutton(form,text="Скрыть Roblox • включает фон, Стоп возвращает окно",
                       variable=self.hide_game,command=lambda:self.background.set(True) if self.hide_game.get() else None,
                       bg=PANEL,fg=INK,selectcolor=BG,activebackground=PANEL,
                       activeforeground=GOLD).grid(row=5,column=0,columnspan=2,sticky="w")
        tools=tk.Frame(form,bg=PANEL)
        tools.grid(row=8,column=0,columnspan=2,sticky="w",pady=8)
        self.inspect = button(tools, "Проверить шкалу", lambda: self.start(True))
        self.template = button(tools, "Шаблон Make Honey…", self.choose)
        meter=row()
        tk.Label(meter,text="Статус",bg=PANEL,fg=SOFT).pack(side="left")
        tk.Label(meter,textvariable=self.status,bg=PANEL,fg=INK,width=22,anchor="w").pack(side="left",padx=12)
        tk.Label(meter,text="Рюкзак",bg=PANEL,fg=SOFT).pack(side="left")
        tk.Label(meter,textvariable=self.percent,bg=PANEL,fg=INK,width=8).pack(side="right")
        self.bar=ttk.Progressbar(meter,maximum=100)
        self.bar.pack(fill="x",padx=12,pady=5)
        actions=row(BG)
        self.start_btn=button(actions,"   Старт   ",lambda:self.start(False),GOLD)
        self.quest_btn=button(actions,"Выполнять квесты",self.start_quests)
        button(actions,"Пауза   F2",self.pause)
        button(actions,"Стоп   F3",self.stop)
        tk.Label(actions,text="F1  Продолжить",bg=BG,fg=SOFT).pack(side="left",padx=6)
        self.view_btn=button(actions,"Просмотр игры",lambda:tabs.select(self.live.page))
        for control in actions.winfo_children():
            if isinstance(control, tk.Button): control.configure(padx=8)
        self.view_btn.pack_configure(side="right",padx=0)
        self.log=tk.Text(self,height=2,bg=PANEL,fg=SOFT,relief="flat",padx=8,pady=4,
                         state="disabled",wrap="word",font="Inter 9")
        self.log.pack(padx=16,pady=(0,8),fill="x")
        self.session = existing_session()
        if self.session:
            speed_file = self.session.address.with_name("walk-speed")
            if speed_file.is_file():
                try:
                    value=float(speed_file.read_text(encoding="utf-8"))
                    if 14<=value<=60:
                        self.session_speed=value
                except (ValueError,OSError):
                    pass
            marker = self.session.address.with_name("claimed-slot")
            if marker.is_file() and marker.read_text(encoding="utf-8").strip() in list("123456"):
                self.claimed = int(marker.read_text(encoding="utf-8"))
                self.slot_label.set(f"  Сейчас №{self.claimed}")
            self.write("Подключено к текущей игре. Оставьте первое окно приложения открытым.")
        else:
            self.write("Фон • не сворачивайте окно Roblox" if self.background.get() else "После «Старт» оставьте Roblox активным. После смены окна вернитесь в игру и нажмите F1.")
        self.write(f"Windows {VERSION} • {status}")
        self.tour=Tour(self,tabs)
        self.protocol("WM_DELETE_WINDOW", self.exit_app)
        self.after(80, self.poll)

    def write(self, text):
        if text.startswith(("Не удалось прочитать рюкзак","Ошибка • Рюкзак","Старт •")):
            self.percent.set("—")
            self.bar["value"]=0
        if text.startswith("Рюкзак ") and text.endswith("%"):
            self.percent.set(text.split()[1])
            self.bar["value"] = float(self.percent.get().rstrip("%"))
            return
        if text.startswith(("Старт", "Скорость", "Улей", "Поле", "Пушка", "Возврат",
                            "Пешком", "Ищу", "Вижу", "Нет движения", "Ошибка", "Цикл", "Шкала", "Лимит", "Порог заполнения", "Задача в очереди")):
            try:
                trace = DATA / "route.log"
                if trace.exists() and trace.stat().st_size > 256000:
                    trace.replace(DATA / "route.previous.log")
                with trace.open("a", encoding="utf-8") as out:
                    print(time.strftime("%Y-%m-%d %H:%M:%S"), text, file=out)
            except OSError:
                pass  # Diagnostics must not interrupt the stop button.
        self.log.configure(state="normal")
        self.log.insert("end", time.strftime("%H:%M:%S   ") + text + "\n")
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

    def start(self, inspect, quest_run=False):
        if self.tour.active:
            return
        if inspect and not (self.session and self.session.ready):
            return self.write("Проверка доступна после запуска игры кнопкой «Старт».")
        if self.busy:
            return
        cfg = self.save()
        if not cfg:
            return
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
                validate(cfg["plan"])
            except ValueError as exc:
                return messagebox.showerror("План",str(exc))
        if not inspect and not cfg["calibrated"]:
            return self.write("Сначала проверьте шкалу и маршруты, затем подтвердите на вкладке «Система».")
        if inspect=="talk" and not cfg["npc_path"]:
            self.write("Без маршрута • проверю подсказку рядом с персонажем")
        self.cancel.clear()
        self.running_quests = not inspect and cfg.get("quest_mode",False)
        self.busy = True
        self.percent.set("—")
        self.bar["value"] = 0
        for b in (self.start_btn, self.quest_btn, self.quests.run_button, self.inspect, self.template):
            b.configure(state="disabled")
        self.status.set("Проверка" if inspect else "Подготовка")
        self.write("Чтение журнала" if inspect=="scan" else "Проверка NPC" if inspect=="talk" else "Через 4 с сохранится screen.png." if inspect else "Старт • F2 пауза, F3 стоп")
        if self.running_quests:
            self.write("Квесты • проверю журнал и выберу цель на полях из очереди.")
        threading.Thread(target=self.worker, args=(cfg, inspect), daemon=True).start()

    def measure(self):
        try:
            self.events.put(("profile",*performance.benchmark()))
        except Exception as exc:
            self.events.put(f"Auto • резервный режим Lite • {exc}")

    def worker(self, cfg, inspect):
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
                io = Remote(cfg["keyboard"], stack, self.session)
                self.io = io
                if self.cancel.is_set():
                    return
                io.active.set()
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
                    if slot is None:
                        return self.events.put("У своего улья выберите его номер вместо «Авто» и нажмите «Старт».")
                    self.session.address.with_name("claimed-slot").write_text(str(slot))
                    self.events.put(("hive",slot))
                    cfg["hive"] = slot
                    self.join_pending = False
                io.hold("", 1)
                def frame():
                    io.wait()
                    return vision.check_game(vision.capture("",self.session.env))
                if inspect=="scan":
                    quests.scan(io,frame,self.events.put)
                elif inspect=="talk":
                    quests.visit(io,cfg,frame,self.events.put)
                else:
                    main.run(io, cfg, honey, self.events.put, self.session.env)
        except Exception as exc:
            self.events.put(f"Ошибка • {exc}")
        finally:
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
            elif item is None:
                self.quests.reload()
                self.busy = False
                self.status.set("Готов к запуску")
                for b in (self.start_btn, self.quest_btn, self.quests.run_button, self.inspect, self.template):
                    b.configure(state="normal")
            else:
                self.write(item)
        io = self.io
        if io:
            self.status.set("Остановка" if io.done else ("Выполняю квесты" if self.running_quests else "Работает") if io.active.is_set() else "Ожидание F1")
        if self.closing and not self.busy:
            if self.session:
                self.session.close()
            self.destroy()
        else:
            self.after(80, self.poll)


def run():
    if "--self-test" in sys.argv:
        import traceback
        try:
            a = App()
            a.update()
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
