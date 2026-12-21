"""Compact gathering controls sharing the route editor's Tk variables."""
import tkinter as tk
import natro_routes
from tkinter import ttk
from plans import FIELD, GROUPS, PATTERNS
from theme import BG, PANEL, INK, SOFT, GOLD, LINE, ERROR, card, action, text
from editor import check
from field_picker import Stamps, FieldPicker

FIELDS=GROUPS[FIELD]


class Gather:
    def __init__(self,app,tabs):
        self.editor = app.editor
        self.tabs = tabs
        self.vars = self.editor.vars
        self.page = tk.Frame(tabs,bg=BG)
        tabs.insert(0,self.page,text="Сбор")
        self.page.columnconfigure(0,weight=3,minsize=474)
        self.page.columnconfigure(1,weight=2,minsize=386)
        self.page.rowconfigure(1,weight=1)

        heading = tk.Frame(self.page,bg=BG)
        heading.grid(row=0,column=0,columnspan=2,sticky="ew",padx=2,pady=(8,8))
        copy = tk.Frame(heading,bg=BG)
        copy.pack(side="left")
        text(copy,"Сбор нектара",size=19,bold=True,fg=INK).pack(anchor="w")
        text(copy,"Очередь определяет порядок обхода полей.").pack(anchor="w",pady=(2,0))
        hive = tk.Frame(heading,bg=BG)
        hive.pack(side="right")
        self.route_mode = self.editor.route_mode
        self.bees = tk.StringVar(value=str(app.cfg.get("route_bees", 0)))
        text(hive,"Маршруты").pack(side="left")
        self.route_picker = ttk.Combobox(hive,textvariable=self.route_mode,values=natro_routes.MODES,
                                         width=15,state="readonly",style="Compact.TCombobox")
        self.route_picker.pack(side="left",padx=(5,10))
        text(hive,"Пчёл").pack(side="left")
        self.bee_picker = ttk.Combobox(hive,textvariable=self.bees,values=list(range(51)),
                                       width=3,state="readonly",style="Compact.TCombobox")
        self.bee_picker.pack(side="left",padx=(4,10))
        text(hive,"Улей").pack(side="left")
        self.hive = ttk.Combobox(hive,textvariable=app.fields["hive"],values=["Авто",*range(1,7)],
                                state="readonly",width=7)
        self.hive.pack(side="left",padx=(7,0))
        text(hive,variable=app.slot_label,fg=GOLD).pack(side="left")

        queue_card = card(self.page)
        queue_card.grid(row=1,column=0,sticky="nsew",padx=(0,6))
        queue_header = tk.Frame(queue_card,bg=PANEL)
        queue_header.pack(fill="x",pady=(0,8))
        text(queue_header,"Очередь полей",size=12,bold=True,fg=INK).pack(side="left")
        self.count = tk.StringVar()
        text(queue_header,variable=self.count,size=9).pack(side="right",padx=(8,0))

        self.stamps = Stamps(self.page,FIELDS)
        row = tk.Frame(queue_card,bg=PANEL)
        row.pack(fill="x",pady=(0,8))
        self.extra = FieldPicker(row,self.stamps)
        self.extra.pack(side="left",fill="x",expand=True,padx=(0,6))
        self.add_button = action(row,"Добавить",self.add)
        self.add_button.pack(side="right")

        order = tk.Frame(queue_card,bg=PANEL)
        order.pack(side="bottom",fill="x",pady=(8,0))
        self.up_button = action(order,"↑  Выше",lambda:self.move(-1))
        self.up_button.pack(side="left",padx=(0,6))
        self.down_button = action(order,"↓  Ниже",lambda:self.move(1))
        self.down_button.pack(side="left")
        self.remove_button = action(order,"Убрать",self.remove)
        self.remove_button.pack(side="left",padx=(6,0))
        self.edit_button = action(order,"Настройки поля",self.edit)
        self.edit_button.pack(side="right")

        self.table = tk.Frame(queue_card,bg=PANEL)
        self.table.pack(fill="both",expand=True)
        self.queue = ttk.Treeview(self.table,columns=("pattern","minutes","limit","back","remove"),
                                  show="tree headings",height=3,selectmode="browse",style="Queue.Treeview")
        for key,title,width,minimum in zip(("#0",*self.queue["columns"]),
                   ("Поле","Схема","Время","Рюкзак","Возврат","Убр."),
                   (142,62,78,62,63,36),(125,58,75,62,61,35)):
            self.queue.heading(key,text=title,anchor="w" if key!="remove" else "center")
            self.queue.column(key,width=width,minwidth=minimum,anchor="center" if key=="remove" else "w",
                              stretch=key=="#0")
        scroll = ttk.Scrollbar(self.table,command=self.queue.yview)
        scroll.pack(side="right",fill="y")
        self.queue.configure(yscrollcommand=scroll.set)
        self.queue.pack(fill="both",expand=True)
        self.empty = text(self.table,"В очереди нет полей. Выберите поле выше и нажмите «Добавить».",size=9,wraplength=280)

        settings = card(self.page,pad=10)
        settings.grid(row=1,column=1,sticky="nsew",padx=(6,0))
        settings_head = tk.Frame(settings,bg=PANEL)
        settings_head.pack(fill="x",pady=(0,5))
        text(settings_head,"Настройки сбора",size=12,bold=True,fg=INK).pack(side="left")
        text(settings_head,"Для всех полей",size=9).pack(side="right",padx=(6,0))
        self.card = tk.Frame(settings,bg=PANEL)
        self.card.pack(fill="both",expand=True)
        self.queue.bind("<<TreeviewSelect>>",self.select)
        self.queue.bind("<Button-1>",self.row_action)
        self.queue.bind("<Double-1>",self.double_action)
        self.queue.bind("<Motion>",lambda e:self.queue.configure(
            cursor="hand2" if self.remove_target(e) else ""))
        self.queue.bind("<Delete>",lambda e:self.remove())
        self.name = None
        self.pending = None
        self.pending_draw = None
        self.last_draw = None
        for name in FIELDS:
            for key in ("enabled","order"):
                self.vars[name][key].trace_add("write",self.schedule)
        for key in ("minutes","percent","pattern","mirror","width"):
            self.vars[FIELDS[0]][key].trace_add("write",self.schedule)
        self.route_mode.trace_add("write",self.schedule)
        self.refresh()

    def schedule(self,*args):
        if self.pending is None:
            self.pending=self.page.after_idle(self.refresh)

    def names(self):
        def order(n):
            try:return int(self.vars[n]["order"].get())
            except ValueError:return 999
        return sorted([n for n in FIELDS if self.vars[n]["enabled"].get()],key=order)

    def refresh(self):
        self.pending=None
        self.bee_picker.configure(state="readonly" if self.route_mode.get()!="Nectar" else "disabled")
        names=self.names()
        available=[n for n in FIELDS if n not in names]
        self.count.set(f"Полей: {len(names)}")
        self.extra.values=available
        self.add_button.state(["!disabled" if available else "disabled"])
        if names:
            self.empty.place_forget()
        else:
            self.empty.place(relx=.5,rely=.54,anchor="center")
        if self.extra.get() not in available:self.extra.set(available[0] if available else "")
        for n in self.queue.get_children():
            if n not in names:self.queue.delete(n)
        for i,n in enumerate(names):
            v=self.vars[n]
            data=(f" {i+1}  {n}",v["pattern"].get(),"Без лимита" if v["minutes"].get().replace(",",".") in ("0","0.0") else v["minutes"].get()+" мин",
                  v["percent"].get()+"%","К улью" if self.route_mode.get()!="Nectar" or self.editor.data[n]["back"] else "Нет пути","−")
            if self.queue.exists(n):
                self.queue.item(n,text=data[0],values=data[1:])
                self.queue.move(n,"",i)
            else:self.queue.insert("","end",iid=n,text=data[0],image=self.stamps.small[n],values=data[1:])
        if self.name not in names:self.show(names[0] if names else None)
        if self.name:
            if self.queue.selection()!=(self.name,):self.queue.selection_set(self.name)
            self.schedule_draw()
        elif not self.card.winfo_children():self.show(None)
        self.sync_order()

    def sync_order(self):
        names = self.names()
        i = names.index(self.name) if self.name in names else -1
        self.up_button.state(["!disabled" if i>0 else "disabled"])
        self.down_button.state(["!disabled" if 0<=i<len(names)-1 else "disabled"])
        self.edit_button.state(["!disabled" if i>=0 else "disabled"])
        self.remove_button.state(["!disabled" if i>=0 else "disabled"])

    def select(self,event):
        sel=self.queue.selection()
        if sel and sel[0]!=self.name:self.show(sel[0])

    def arrange(self,names):
        for i,n in enumerate(names,1):self.vars[n]["order"].set(str(i))

    def move(self,delta):
        names=self.names()
        if self.name not in names:return
        i=names.index(self.name)
        j=i+delta
        if 0<=j<len(names):
            names[i],names[j]=names[j],names[i]
            self.arrange(names)
            self.page.after_idle(lambda:self.queue.see(self.name) if self.name else None)

    def add(self):
        n=self.extra.get()
        names=self.names()
        if n in FIELDS and n not in names:
            self.vars[n]["enabled"].set(True)
            self.arrange(names+[n])
            self.show(n)
            self.page.after_idle(lambda:self.queue.see(n) if self.queue.exists(n) else None)

    def remove_target(self,event):
        if self.queue.identify_region(event.x,event.y)=="cell" and self.queue.identify_column(event.x)=="#5":
            return self.queue.identify_row(event.y)

    def row_action(self,event):
        name=self.remove_target(event)
        if name:
            self.remove(name)
            return "break"

    def double_action(self,event):
        if self.queue.identify_column(event.x)=="#5":
            return "break"
        if self.queue.identify_row(event.y):
            self.edit()

    def remove(self,name=None):
        name=name or self.name
        if name:
            self.vars[name]["enabled"].set(False)
            self.arrange(self.names())

    def edit(self):
        if not self.name:return
        box,pane=self.editor.pages[FIELD]
        box.selection_set(self.name)
        box.see(self.name)
        self.tabs.select(pane.master)

    def replace(self,event):
        n=self.choice.get()
        names=self.names()
        if n not in names:
            names[names.index(self.name)]=n
            self.vars[self.name]["enabled"].set(False)
            self.vars[n]["enabled"].set(True)
            self.arrange(names)
        self.show(n)
        self.schedule()

    def show(self,name):
        self.name = name
        self.last_draw = None
        for child in self.card.winfo_children():
            child.destroy()
        self.sync_order()
        if not name:
            text(self.card,"Выберите поле в очереди, чтобы настроить сбор.",wraplength=290).pack(anchor="w",pady=(10,0))
            return
        v = self.vars[name]
        top = tk.Frame(self.card,bg=PANEL)
        top.pack(fill="x",pady=(0,7))
        top.columnconfigure(0,weight=3)
        top.columnconfigure(1,weight=2)
        control = tk.Frame(top,bg=PANEL)
        control.grid(row=0,column=0,sticky="nsew",padx=(0,9))
        text(control,"Заменить поле",size=9).pack(anchor="w",pady=(0,3))
        self.choice = FieldPicker(control,self.stamps,FIELDS)
        self.choice.configure(padx=7,pady=3)
        self.choice.set(name)
        self.choice.pack(fill="x")
        self.choice.bind("<<ComboboxSelected>>",self.replace)

        text(control,"Схема движения",size=9).pack(anchor="w",pady=(3,1))
        ttk.Combobox(control,textvariable=v["pattern"],values=list(PATTERNS),state="readonly",
                     style="Compact.TCombobox",width=11).pack(fill="x")
        self.preview = tk.Canvas(top,width=136,height=64,bg=BG,highlightthickness=0)
        self.preview.grid(row=0,column=1,sticky="nsew")
        self.preview.bind("<Configure>",self.schedule_draw)
        self.preview.bind("<Map>",self.schedule_draw)

        grid = tk.Frame(self.card,bg=PANEL)
        grid.pack(fill="x")
        grid.columnconfigure((0,1),weight=1,uniform="field")
        for i,(group,items) in enumerate((
                ("Лимиты",(("minutes","Минуты"),("percent","Рюкзак, %"),("rounds","Круги"),("repeat","Повторы"))),
                ("Движение",(("step","Шаг, с"),("width","Ширина ×"),("sprinkler","Поливалка"))))):
            col = tk.Frame(grid,bg=PANEL)
            col.grid(row=0,column=i,sticky="nsew",padx=(0,6) if not i else (6,0))
            text(col,group,bold=True,fg=INK,size=9).pack(anchor="w",pady=(0,4))
            for key,title in items:
                line = tk.Frame(col,bg=PANEL)
                line.pack(fill="x",pady=(0,2))
                text(line,title,size=9).pack(side="left")
                ttk.Entry(line,textvariable=v[key],width=5,style="Compact.TEntry").pack(side="right")
            if i:
                check(col,"Отразить маршрут",v["mirror"]).pack(anchor="w")
        self.warning = text(self.card,"",size=8,wraplength=340)
        self.warning.pack(fill="x",pady=(3,0))
        self.schedule_draw()

    def schedule_draw(self,*_):
        if self.pending_draw is None:
            self.pending_draw = self.page.after_idle(self.draw)

    def draw(self):
        self.pending_draw = None
        if self.name is None:
            return
        v = self.vars[self.name]
        note = "0 отключает лимит минут, кругов или поливалку."
        warning = ""
        if self.route_mode.get()!="Nectar":
            note = "Тестовый путь. Укажите число пчёл. Начните с выключенным Shift Lock."
        elif not self.editor.data[self.name]["route"]:
            warning = "Путь пока недоступен. Выберите другое поле."
        elif not self.editor.data[self.name]["back"]:
            warning = "Нет обратного пути. После сбора персонаж останется на поле."
        self.warning.configure(text=warning or note,fg=ERROR if warning else SOFT)
        c = self.preview
        cw,ch = c.winfo_width(),c.winfo_height()
        pattern, mirror, width = v["pattern"].get(),v["mirror"].get(),v["width"].get()
        key = (cw,ch,pattern,mirror,width)
        if cw<48 or ch<32 or key==self.last_draw or not c.winfo_viewable():
            return
        self.last_draw = key
        c.delete("all")
        for i in range(14,cw,22):
            for j in range(13,ch,19):
                c.create_oval(i,j,i+2,j+2,fill=LINE,outline="")
        try:
            width = max(.1,min(5,float(width.replace(",","."))))
        except ValueError:
            width = 1
        pts = [(0,0)]
        for step in PATTERNS.get(pattern,"").split():
            x,y = pts[-1]
            dx = int("D" in step)-int("A" in step)
            pts.append((x+dx*(-1 if mirror else 1)*(width if len(step)==1 else 1),
                        y+int("S" in step)-int("W" in step)))
        if len(pts)<2:
            return
        xs,ys = zip(*pts)
        scale = min((cw-52)/max(.1,max(xs)-min(xs)),(ch-22)/max(.1,max(ys)-min(ys)))
        pts = [(cw/2+(x-(max(xs)+min(xs))/2)*scale,ch/2+(y-(max(ys)+min(ys))/2)*scale) for x,y in pts]
        c.create_line(*pts,fill=GOLD,width=2,joinstyle="round",capstyle="round")
        for a,b in zip(pts,pts[1:]):
            if a!=b:
                mid = tuple((u+v)/2 for u,v in zip(a,b))
                c.create_line(*a,*mid,fill=GOLD,width=2,arrow="last",arrowshape=(7,8,4))
                break
        x,y = pts[0]
        c.create_oval(x-4,y-4,x+4,y+4,fill=BG,outline=GOLD,width=2)
