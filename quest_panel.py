from updater import DATA
import tkinter as tk
from tkinter import ttk
from theme import BLUE, button
import plans
import quests
from editor import PANEL,INK,SOFT,GOLD,BG,check,label


class Panel:
    def __init__(self,app,tabs):
        cfg=app.cfg
        self.options={}
        panel=tk.Frame(tabs,bg=PANEL,padx=14,pady=10)
        tabs.insert(1,panel,text="Квесты и зрение")
        left=tk.Frame(panel,bg=PANEL)
        left.pack(side="left",fill="both",padx=(0,22))
        right=tk.Frame(panel,bg=PANEL)
        right.pack(side="left",expand=True,fill="both")
        launch=tk.Frame(left,bg=PANEL)
        launch.pack(fill="x",pady=(0,5))
        self.run_button=button(launch,"▶   Выполнять квесты",app.start_quests,BLUE)
        self.run_button.pack_configure(fill="x",expand=True,padx=0)
        label(left,"Цели сбора на полях из очереди • журнал EN").pack(fill="x",pady=(0,10))
        label(left,"СБОР И НАВИГАЦИЯ",GOLD).pack(fill="x")
        for key,title in [("tokens","Нейросеть • подходить к токенам β"),
                          ("steer","Коррекция по расположению цветов"),
                          ("quest_mode","Включать квесты и при обычном старте"),
                          ("auto_npc","При «Talk to» посетить выбранного NPC")]:
            var=self.options[key]=tk.BooleanVar(value=cfg.get(key,key in ("tokens","steer")))
            check(left,title,var).pack(fill="x")
        label(left,"СОБЕСЕДНИК",GOLD).pack(fill="x",pady=(8,0))
        self.npc=tk.StringVar(value=cfg.get("npc","Black Bear"))
        self.routes=cfg.get("npc_routes",{"Black Bear":quests.BLACK_ROUTE})
        self.current=self.npc.get()
        combo=ttk.Combobox(left,values=quests.NPCS,state="readonly",textvariable=self.npc)
        combo.pack(fill="x",pady=4)
        combo.bind("<<ComboboxSelected>>",self.select)
        self.path_note=label(left,"")
        self.path_note.pack(fill="x",pady=8)
        self.select()
        ttk.Button(left,text="Подойти и поговорить",command=lambda:app.start("talk")).pack(fill="x")
        label(right,"ЖУРНАЛ ЗАДАНИЙ   /   EN",GOLD).pack(fill="x")
        self.summary=label(right,"")
        self.summary.configure(wraplength=465,justify="left")
        self.summary.pack(fill="x",pady=6)
        body=tk.Frame(right,bg=BG)
        body.pack(fill="both",expand=True)
        self.text=tk.Text(body,width=36,height=10,bg=BG,fg=INK,wrap="word",padx=9,pady=7)
        scroll=ttk.Scrollbar(body,command=self.text.yview)
        scroll.pack(side="right",fill="y")
        self.text.configure(yscrollcommand=scroll.set)
        self.text.pack(fill="both",expand=True)
        ttk.Button(right,text="Прочитать журнал в игре",command=lambda:app.start("scan")).pack(fill="x",pady=(7,0))
        self.reload()

    def reload(self):
        p=DATA/"journal.txt"
        text=p.read_text(encoding="utf-8") if p.exists() else ""
        self.summary.configure(text=" • ".join(quests.targets(text)) or "Нет распознанных целей")
        self.text.configure(state="normal")
        self.text.delete("1.0","end")
        self.text.insert("1.0",text)
        self.text.configure(state="disabled")

    def select(self,event=None):
        self.current=self.npc.get()
        ready=bool(self.routes.get(self.current,"").strip())
        self.path_note.configure(text="Путь от улья загружен" if ready else "Подойдите к персонажу вручную")

    def settings(self):
        path=plans.parse(self.routes.get(self.current,""))
        return dict(npc=self.current,npc_routes=dict(self.routes),npc_path=path,
                    **{k:v.get() for k,v in self.options.items()})
