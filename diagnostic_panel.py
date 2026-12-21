"""Tk view for local diagnostic sessions. Game work stays on the existing worker."""
import json
import os
import subprocess
import threading
import tkinter as tk
from tkinter import ttk, messagebox

import diagnostics as diag
import natro_routes
from theme import action, text, card, BG, PANEL, INK, GOLD, SOFT


class Panel:
    def __init__(self, app, root):
        self.app, self.root = app, root
        self.window = self.folder = self.session = None
        self.replaying = False
        self.choice = tk.StringVar(app, value=diag.pine.NAME)
        self.count = tk.StringVar(app, value="10")
        self.seconds = tk.StringVar(app, value="20")
        self.frames = tk.BooleanVar(app, value=True)
        self.hint = tk.StringVar(app, value="Отчёты остаются на этом компьютере")
        self.buttons = []

    def show(self):
        if self.window is not None:
            self.window.deiconify()
            self.window.lift()
            return
        w = self.window = tk.Toplevel(self.app, bg=BG)
        w.title("Nectar Macro • Диагностика")
        w.geometry("832x636")
        w.minsize(790, 550)
        w.protocol("WM_DELETE_WINDOW", w.withdraw)
        head = tk.Frame(w, bg=BG)
        head.pack(fill="x", padx=16, pady=(14,8))
        text(head,"Диагностика",size=17,bold=True,fg=INK).pack(side="left")
        action(head,"Стоп  ·  F3",self.app.stop,danger=True).pack(side="right")
        action(head,"Пауза  ·  F2",self.app.pause).pack(side="right",padx=6)
        top = card(w)
        top.pack(fill="x",padx=16)
        line = tk.Frame(top,bg=PANEL)
        line.pack(fill="x")
        for label, choice in (("Все 17 полей",diag.ALL_FIELDS),("Все маршруты",diag.ALL_ROUTES)):
            btn = action(line,label,lambda c=choice:self.start(c),primary=True)
            btn.pack(side="left",padx=(0,8))
            self.buttons.append(btn)
        self.resume = action(line,"Продолжить серию",self.continue_run)
        self.resume.pack(side="right")
        text(top,"Возврат и сдача мёда • Nectar — 4 поля, Natro — 17. Выберите маршруты на вкладке «Сбор».",
             size=9).pack(anchor="w",pady=(8,0))
        text(top,"Все маршруты включают NPC, мобов и задачи. Отсутствующие пути пропускаются.",
             size=9).pack(anchor="w")
        row = tk.Frame(top,bg=PANEL)
        row.pack(fill="x",pady=(12,6))
        for label, var, options, width in (
                ("Серия",self.choice,(diag.QUEUE, *diag.FIELDS),22),
                ("Попыток",self.count,("1","3","5","10","20","50","100"),4),
                ("Сбор, с",self.seconds,("20","60","180"),4)):
            text(row,label,size=9).pack(side="left",padx=(0,4))
            picker = ttk.Combobox(row,textvariable=var,values=options,state="readonly",width=width)
            picker.pack(side="left",padx=(0,10))
            if var is self.choice:
                self.destinations = picker
                self.app.gather.route_mode.trace_add("write",self.mode_changed)
                self.mode_changed()
        btn = action(row,"Запустить серию",lambda:self.start(self.choice.get()))
        btn.pack(side="right")
        self.buttons.append(btn)
        tk.Checkbutton(top,variable=self.frames,text="Сохранять кадры игры за последние 15 с при ошибке или сомнении",
                       bg=PANEL,fg=SOFT,activebackground=PANEL,activeforeground=INK,
                       selectcolor=BG,font=("Inter",9)).pack(anchor="w")
        box = card(w,pad=8)
        box.pack(fill="both",expand=True,padx=16,pady=(10,6))
        self.output = tk.Text(box,wrap="word",bg=PANEL,fg=INK,relief="flat",font=("Inter",10),
                              padx=6,pady=4,state="disabled",height=8)
        scroll = ttk.Scrollbar(box,command=self.output.yview)
        scroll.pack(side="right",fill="y")
        self.output.configure(yscrollcommand=scroll.set)
        self.output.pack(fill="both",expand=True)
        bottom = tk.Frame(w,bg=BG)
        bottom.pack(fill="x",padx=16)
        action(bottom,"Открыть отчёты",self.open_folder).pack(side="left")
        self.replay_btn = action(bottom,"Перепроверить кадры",self.replay)
        self.replay_btn.pack(side="left",padx=6)
        action(bottom,"Скопировать сводку",self.copy).pack(side="right")
        text(w,variable=self.hint,fg=GOLD,size=9,wraplength=750).pack(anchor="w",padx=16,pady=(5,10))
        if self.folder is None:
            self.folder = max((f.parent for f in self.root.glob("*/report.txt")), default=None)
        self.refresh()

    def mode_changed(self,*_):
        options = [diag.QUEUE,*diag.FIELDS]
        if self.app.gather.route_mode.get() != "Nectar":
            options.extend(sorted(natro_routes.destinations(diag.FIELDS)))
        self.destinations.configure(values=options)
        if self.choice.get() not in options:
            self.choice.set(diag.pine.NAME)

    def start(self, choice):
        self.app.start(False, diagnostic=(choice,int(self.count.get()),int(self.seconds.get()),self.frames.get()))

    def continue_run(self):
        if self.session:
            self.app.start(False, diagnostic=self.session)

    def configure(self, cfg, request):
        if isinstance(request, diag.Series):
            prepared = diag.prepare(cfg, *request.options[:3])
            if (list(prepared["_targets"]) != list(request.data["targets"])
                    or request.data["mode"] != cfg.get("route_mode","Nectar")
                    or request.data["bees"] != cfg.get("route_bees",0)):
                raise ValueError("Очередь изменилась. Начните новую серию.")
            return prepared
        return diag.prepare(cfg, *request[:3])

    def begin(self, cfg, request):
        if isinstance(request, diag.Series):
            self.session = request
            self.session.recorder = None
            self.session.data.update(status="Подготовка",note="")
        else:
            self.session = diag.Series(self.root, cfg, request[3], self.app.events.put)
            self.session.options = request
        cfg["_series"] = self.session

    def refresh(self, folder=None):
        if folder:
            self.folder = folder
        if not self.window:
            return
        disabled = self.app.busy or self.replaying
        for button in self.buttons:
            button.configure(state="disabled" if disabled else "normal")
        data = self.session.data if self.session else {}
        can_resume = data.get("status") == "Остановлено" and len(data["attempts"]) < data["target"]
        self.resume.configure(state="normal" if can_resume and not disabled else "disabled")
        self.replay_btn.configure(state="normal" if self.folder and not disabled else "disabled")
        if self.folder:
            try:
                body = (self.folder/"report.txt").read_text(encoding="utf-8")
            except OSError as exc:
                body = str(exc)
            self.hint.set(f"Локальная серия • {self.folder.name}")
        else:
            body = ("Выберите проверку сверху. Для своей серии укажите поле и число попыток.\n\n"
                    "Если путь прервался, макрос отпустит клавиши и проверит рюкзак. "
                    "При трёх пустых показаниях он сможет перейти к следующему маршруту. "
                    "Если в рюкзаке пыльца или шкала не видна, серия остановится без Reset. "
                    "Вернитесь к улью, сдайте пыльцу и нажмите «Продолжить серию».")
        self.output.configure(state="normal")
        self.output.delete("1.0","end")
        self.output.insert("1.0",body)
        self.output.configure(state="disabled")

    def open_folder(self):
        try:
            self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
            folder = self.folder or self.root
            if os.name == "nt":
                os.startfile(folder)
            else:
                subprocess.Popen(["xdg-open",str(folder)])
        except OSError as exc:
            messagebox.showerror("Отчёты",str(exc),parent=self.window)

    def copy(self):
        if self.folder is None:
            return
        try:
            data = json.loads((self.folder/"report.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            self.hint.set(str(exc))
            return
        self.window.clipboard_clear()
        self.window.clipboard_append(diag.summary(data, compact=True))
        self.hint.set("Сводка скопирована без кадров")

    def replay(self):
        if not self.folder or self.replaying or self.app.busy:
            return
        self.replaying = True
        self.refresh()
        self.hint.set("Проверяю сохранённые кадры без запуска игры…")
        def worker(folder):
            try:
                result = diag.replay(folder)
            except Exception as exc:
                result = str(exc)
            self.app.events.put(("replayed",result))
        threading.Thread(target=worker,args=(self.folder,),daemon=True).start()
