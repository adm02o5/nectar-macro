"""Quest NPC browser. Reading goals and talking to a verified NPC are distinct."""
from pathlib import Path
import tkinter as tk
from tkinter import ttk

import plans
import quests
from editor import check
from theme import BG, PANEL, INK, SOFT, GOLD, action, card, text

BEAR_NAMES = ("Black Bear","Brown Bear","Dapper Bear","Polar Bear","Mother Bear","Science Bear","Panda Bear")
OTHER = "other_npcs"
PORTRAIT_DIR = Path(__file__).with_name("quest_portraits")


def missing_portrait(parent):
    """Neutral photo placeholder, not an illustration of a game character."""
    image = tk.PhotoImage(master=parent,width=72,height=72)
    image.put("#3a3229",to=(0,0,72,72))
    image.put("#8b7a67",to=(22,22,50,50))
    image.put("#3a3229",to=(24,24,48,48))
    image.put("#8b7a67",to=(31,34,41,38))
    return image


def load_portrait(parent,name,directory=PORTRAIT_DIR):
    if name not in BEAR_NAMES:
        return None
    path = directory/(name.lower().replace(" ","-")+".png")
    try:
        image = tk.PhotoImage(master=parent,file=str(path))
    except (OSError,tk.TclError):
        return None
    return image if (image.width(),image.height())==(72,72) else None


def built_in_path(name,raw,claimed,join_pending):
    """Offer the built-in approach only from a known, supported hive."""
    if name!="Black Bear" or claimed not in quests.BLACK_SLOTS or join_pending:
        return []
    path=plans.parse(raw)
    return quests.black_route(claimed) if path==plans.parse(quests.BLACK_ROUTE) else []


class Panel:
    def __init__(self,app,tabs):
        self.app = app
        cfg = app.cfg
        self.options = {key:tk.BooleanVar(value=cfg.get(key,key in ("tokens","steer")))
                        for key in ("tokens","steer","quest_mode","auto_npc")}
        self.routes = cfg.get("npc_routes",{"Black Bear":quests.BLACK_ROUTE})
        self.current = cfg.get("npc","Black Bear")
        self.last_state = None
        self.details = None
        self.summary = ""
        self.journal = ""
        panel = self.page = tk.Frame(tabs,bg=BG)
        tabs.insert(1,panel,text="Квесты и ИИ")
        panel.columnconfigure(0,weight=1,minsize=272)
        panel.columnconfigure(1,weight=2,minsize=412)
        panel.rowconfigure(1,weight=1)

        heading = tk.Frame(panel,bg=BG)
        heading.grid(row=0,column=0,columnspan=2,sticky="ew",padx=2,pady=(8,8))
        title = tk.Frame(heading,bg=BG)
        title.pack(side="left")
        text(title,"Квесты",size=19,bold=True,fg=INK).pack(anchor="w")
        text(title,"Выберите персонажа.",size=9).pack(anchor="w",pady=(2,0))
        action(heading,"Настройки ИИ и журнал…",self.open_details).pack(side="right")

        left = card(panel,pad=8)
        left.grid(row=1,column=0,sticky="nsew",padx=(0,6))
        text(left,"Медведи",size=11,bold=True,fg=INK).pack(anchor="w",padx=4,pady=(1,5))
        scroll = ttk.Scrollbar(left)
        scroll.pack(side="right",fill="y")
        self.listing = ttk.Treeview(left,show="tree",selectmode="browse",height=8,yscrollcommand=scroll.set)
        self.listing.column("#0",width=230)
        self.listing.pack(fill="both",expand=True)
        scroll.configure(command=self.listing.yview)
        fallback = missing_portrait(panel)
        self.portraits = {name:load_portrait(panel,name) or fallback for name in quests.NPCS}
        self.icons = {name:pic.subsample(2) for name,pic in self.portraits.items()}
        for name in BEAR_NAMES:
            self.listing.insert("","end",iid=name,text="  "+name,image=self.icons[name])
        self.listing.insert("","end",iid=OTHER,text="Другие персонажи",open=self.current not in BEAR_NAMES)
        for name in quests.NPCS:
            if name not in BEAR_NAMES:
                self.listing.insert(OTHER,"end",iid=name,text="  "+name,image=self.icons[name])
        if self.listing.exists(self.current):
            self.listing.selection_set(self.current)
            self.listing.focus(self.current)
            self.listing.see(self.current)
        self.listing.bind("<<TreeviewSelect>>",self.select)
        self.listing.bind("<Return>",self.select)

        right = card(panel,pad=14)
        right.grid(row=1,column=1,sticky="nsew",padx=(6,0))
        name_row = tk.Frame(right,bg=PANEL)
        name_row.pack(fill="x",pady=(2,12))
        self.portrait = tk.Label(name_row,bg=PANEL,bd=0)
        self.portrait.pack(side="left",padx=(0,10))
        self.name = text(name_row,"",size=16,bold=True,fg=INK)
        self.name.pack(side="left")

        actions = tk.Frame(right,bg=PANEL)
        actions.pack(fill="x")
        self.run_button = action(actions,"Выполнить квест",None)
        self.run_button.pack(side="left",padx=(0,6))
        self.run_button.state(["disabled"])
        self.take_button = action(actions,"Взять новый",self.take,primary=True)
        self.take_button.pack(side="left")
        self.take_note = text(right,"",wraplength=390)
        self.take_note.pack(fill="x",pady=(10,0))
        separator = tk.Frame(right,height=1,bg=BG)
        separator.pack(fill="x",pady=13)
        text(right,"Сбор по заданиям",size=11,bold=True,fg=INK).pack(anchor="w")
        fallback = text(right,"Журнал пока не связывает цели с медведями. Для сбора по всем распознанным целям нажмите «Выполнять квесты» вверху.",wraplength=390)
        fallback.pack(fill="x",pady=(4,0))
        right.bind("<Configure>",lambda event:[
            w.configure(wraplength=max(260,event.width-30)) for w in (self.take_note,fallback)])
        self.show()
        self.reload()

    def select(self,event=None):
        selected = self.listing.selection()
        if selected and selected[0] in quests.NPCS and self.current!=selected[0]:
            self.current = selected[0]
            self.show()

    def show(self):
        self.name.configure(text=self.current)
        self.portrait.configure(image=self.portraits.get(self.current,""))
        self.last_state = None
        self.refresh_actions()

    def status(self):
        a = self.app
        if self.current not in quests.NPCS:
            return False,"Этот персонаж не поддерживается."
        if a.busy or a.shutdown_pending or a.closing:
            return False,"Дождитесь окончания текущей операции."
        import natro_routes
        raw = self.routes.get(self.current,"")
        auto = False
        if self.current=="Black Bear" and a.claimed in quests.BLACK_SLOTS and not a.join_pending:
            try:
                auto = bool(built_in_path(self.current,raw,a.claimed,a.join_pending))
            except ValueError:
                return False,"В сохранённом маршруте ошибка. Проверьте настройки."
        if (getattr(a,"gather",None) and a.gather.route_mode.get()!="Nectar"
                and self.current in natro_routes.NPC and a.claimed in range(1,7) and not a.join_pending):
            auto = True
        if not a.session or not a.session.ready:
            return False,("Сначала откройте игру из этой панели. Маршрут к Black Bear доступен от ульев № 2 и № 6."
                          if self.current=="Black Bear" else "Сначала откройте игру из этой панели, затем подойдите к персонажу вручную.")
        if getattr(a.session,"attached",False):
            return False,"Откройте эту вкладку в панели, из которой запустили игру."
        return True,(f"Есть маршрут от улья № {a.claimed}. После разговора проверю журнал."
                     if auto else "Подойдите вручную и дождитесь «Talk to "+self.current+"». Игра выдаст новый квест, если он доступен.")

    def refresh_actions(self):
        state = self.status()
        if state != self.last_state:
            enabled,note = state
            self.take_button.state(["!disabled" if enabled else "disabled"])
            self.take_note.configure(text=note)
            if self.details is not None:
                a = self.app
                can_scan = bool(a.session and a.session.ready and
                                not getattr(a.session,"attached",False) and not (a.busy or a.shutdown_pending or a.closing))
                self.scan.state(["!disabled" if can_scan else "disabled"])
            self.last_state = state

    def take(self):
        if self.status()[0]:
            self.app.start("quest-new")

    def close_details(self):
        self.details.destroy()
        self.details = None

    def open_details(self):
        if self.details is not None:
            self.details.lift()
            return
        dialog = self.details = tk.Toplevel(self.app)
        dialog.title("Nectar Macro · Настройки ИИ и журнал")
        dialog.transient(self.app)
        dialog.geometry("760x444")
        dialog.minsize(610,400)
        dialog.configure(bg=BG,padx=12,pady=12)
        dialog.protocol("WM_DELETE_WINDOW",self.close_details)
        dialog.bind("<Escape>",lambda event:self.close_details())
        prefs = card(dialog)
        prefs.pack(fill="x",pady=(0,8))
        text(prefs,"Настройки ИИ",size=12,bold=True,fg=INK).pack(anchor="w",pady=(0,4))
        for key,title in [("tokens","Нейросеть · подходить к токенам"),("steer","Коррекция по расположению цветов"),
                          ("quest_mode","Включать квесты и при обычном старте"),
                          ("auto_npc","При «Talk to» посетить выбранного NPC")]:
            check(prefs,title,self.options[key]).pack(anchor="w")
        body = card(dialog)
        body.pack(fill="both",expand=True)
        caption = tk.Frame(body,bg=PANEL)
        caption.pack(fill="x",pady=(0,6))
        text(caption,"Журнал заданий · EN",size=12,bold=True,fg=INK).pack(side="left")
        self.scan = action(caption,"Прочитать журнал в игре",lambda:self.app.start("scan"))
        self.scan.pack(side="right")
        self.summary_label = text(body,"",wraplength=540)
        self.summary_label.pack(fill="x",pady=(0,6))
        self.journal_text = tk.Text(body,bg=BG,fg=INK,wrap="word",height=4,relief="flat",padx=8,pady=5)
        bar = ttk.Scrollbar(body,command=self.journal_text.yview)
        bar.pack(side="right",fill="y")
        self.journal_text.configure(yscrollcommand=bar.set)
        self.journal_text.pack(fill="both",expand=True)
        self.render_journal()
        self.last_state = None
        self.refresh_actions()

    def reload(self):
        p = quests.JOURNAL
        try:
            self.journal = p.read_text(encoding="utf-8") if p.exists() else ""
        except (OSError,UnicodeError):
            self.journal = ""
        self.summary = " · ".join(quests.targets(self.journal)) or "Нет распознанных целей"
        if self.details is not None:
            self.render_journal()

    def render_journal(self):
        self.summary_label.configure(text=self.summary)
        self.journal_text.configure(state="normal")
        self.journal_text.delete("1.0","end")
        self.journal_text.insert("1.0",self.journal)
        self.journal_text.configure(state="disabled")

    def settings(self):
        path = plans.parse(self.routes.get(self.current,""))
        return dict(npc=self.current,npc_routes=dict(self.routes),npc_path=path,
                    **{k:v.get() for k,v in self.options.items()})
