"""Compact gathering controls sharing the route editor's Tk variables."""
import tkinter as tk
from tkinter import ttk
from plans import FIELD, GROUPS, PATTERNS
from theme import BG, PANEL, INK, SOFT, GOLD, SURFACE, BLUE, button
from editor import check
from field_picker import Stamps, FieldPicker

FIELDS=GROUPS[FIELD]


def label(parent,text,color=SOFT,bold=False):
    return tk.Label(parent,text=text,bg=parent["bg"],fg=color,anchor="w",
                    font="Inter 10 bold" if bold else "Inter 10")


class Gather:
    def __init__(self,app,tabs):
        self.editor=app.editor
        self.tabs=tabs
        self.vars=self.editor.vars
        self.page=tk.Frame(tabs,bg=BG,padx=10,pady=10)
        tabs.insert(0,self.page,text="✿  Сбор")
        rail=tk.Frame(self.page,bg=BG)
        rail.pack(side="left",fill="y",padx=(0,10))
        for glyph,action in (("＋",self.add),("↑",lambda:self.move(-1)),("↓",lambda:self.move(1)),
                             ("✎",self.edit),("−",self.remove)):
            titles={"＋":"Добавить выбранное поле","↑":"Переместить выше","↓":"Переместить ниже",
                    "✎":"Настройки поля","−":"Убрать из очереди"}
            self.rail_button(rail,glyph,titles[glyph],action)
        self.card=tk.Frame(self.page,bg=PANEL,padx=14,pady=12)
        self.card.pack(fill="x")
        row=tk.Frame(self.page,bg=BG)
        row.pack(fill="x",pady=8)
        label(row,"Очередь полей",INK,True).pack(side="left")
        self.stamps=Stamps(self.page,FIELDS)
        self.extra=FieldPicker(row,self.stamps)
        button(row,"＋ Добавить",self.add).pack_configure(side="right",padx=0)
        self.extra.pack(side="right",padx=8)
        bottom=tk.Frame(self.page,bg=PANEL,padx=10,pady=6)
        bottom.pack(side="bottom",fill="x",pady=(8,0))
        label(bottom,"Улей").pack(side="left")
        self.hive=ttk.Combobox(bottom,textvariable=app.fields["hive"],values=["Авто",*range(1,7)],
                     state="readonly",width=7)
        self.hive.pack(side="left",padx=8)
        tk.Label(bottom,textvariable=app.slot_label,bg=PANEL,fg=GOLD).pack(side="left")
        self.once=check(bottom,"Один цикл",app.once)
        self.once.pack(side="right")
        button(bottom,"Настройки поля",self.edit).pack_configure(side="right",padx=12)
        self.queue=ttk.Treeview(self.page,columns=("pattern","minutes","limit","back"),
                                show="tree headings",height=2,selectmode="browse")
        for key,title,width in zip(("#0",*self.queue["columns"]),("Поле","Паттерн","Время","Рюкзак","Возврат"),(245,144,82,82,135)):
            self.queue.heading(key,text=title,anchor="w")
            self.queue.column(key,width=width,anchor="w")
        scroll=ttk.Scrollbar(self.page,command=self.queue.yview)
        scroll.pack(side="right",fill="y")
        self.queue.configure(yscrollcommand=scroll.set)
        self.queue.pack(fill="both",expand=True)
        self.queue.bind("<<TreeviewSelect>>",self.select)
        self.queue.bind("<Double-1>",lambda e:self.edit())
        self.name=None
        self.job=None
        self.pending=None
        for name in FIELDS:
            for key in ("enabled","order","minutes","percent","pattern","mirror","width"):
                self.vars[name][key].trace_add("write",self.schedule)
        self.refresh()

    def rail_button(self,rail,glyph,title,action):
        icon=tk.Canvas(rail,width=44,height=44,bg=BG,highlightthickness=0,cursor="hand2",takefocus=True)
        icon.pack(pady=(0,6))
        ring=icon.create_oval(2,2,42,42,fill=SURFACE,outline="#717b86")
        icon.create_text(22,21,text=glyph,font="Inter 15",fill=INK)
        tip=tk.Label(self.page,text=title,bg="#121519",fg=INK,padx=10,pady=6)
        def enter(event):
            icon.itemconfigure(ring,fill=BLUE)
            tip.place(x=60,y=icon.winfo_y()+14)
            tip.lift()
        def leave(event):
            icon.itemconfigure(ring,fill=SURFACE)
            tip.place_forget()
        for event in ("<Enter>","<FocusIn>"):icon.bind(event,enter)
        for event in ("<Leave>","<FocusOut>"):icon.bind(event,leave)
        for event in ("<ButtonRelease-1>","<Return>","<space>"):
            icon.bind(event,lambda e:action())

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
        names=self.names()
        available=[n for n in FIELDS if n not in names]
        self.extra.values=available
        if self.extra.get() not in available:self.extra.set(available[0] if available else "")
        for n in self.queue.get_children():
            if n not in names:self.queue.delete(n)
        for i,n in enumerate(names):
            v=self.vars[n]
            data=(f"  {i+1:02}    {n}",v["pattern"].get(),v["minutes"].get()+" мин",
                  v["percent"].get()+"%","К улью" if self.editor.data[n]["back"] else "Нет пути")
            if self.queue.exists(n):
                self.queue.item(n,text=data[0],values=data[1:])
                self.queue.move(n,"",i)
            else:self.queue.insert("","end",iid=n,text=data[0],image=self.stamps.small[n],values=data[1:])
        if self.name not in names:self.show(names[0] if names else None)
        if self.name:
            if self.queue.selection()!=(self.name,):self.queue.selection_set(self.name)
            self.draw()
        elif not self.card.winfo_children():self.show(None)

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

    def remove(self):
        if self.name:
            self.vars[self.name]["enabled"].set(False)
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
        if self.job:self.page.after_cancel(self.job)
        self.job=None
        self.name=name
        for child in self.card.winfo_children():child.destroy()
        if not name:
            label(self.card,"Выберите поле и нажмите «Добавить».",INK).pack()
            return
        v=self.vars[name]
        head=tk.Frame(self.card,bg=PANEL)
        head.pack(fill="x",pady=(0,10))
        label(head,"Время, мин").pack(side="left")
        ttk.Entry(head,textvariable=v["minutes"],width=7).pack(side="left",padx=8)
        ttk.Combobox(head,textvariable=v["pattern"],values=list(PATTERNS),state="readonly",width=16).pack(side="left",padx=6)
        self.choice=FieldPicker(head,self.stamps,FIELDS)
        self.choice.set(name)
        self.choice.pack(side="left",fill="x",expand=True,padx=6)
        self.choice.bind("<<ComboboxSelected>>",self.replace)
        button(head,"✓  Готово",self.page.winfo_toplevel().save,BLUE).pack_configure(padx=0)
        grid=tk.Frame(self.card,bg=PANEL)
        grid.pack(fill="x")
        grid.columnconfigure((0,1),weight=1,uniform="control")
        for i,items in enumerate(((("percent","Рюкзак, %"),("rounds","Кругов"),("repeat","Визитов")),
                                  (("step","Шаг, с"),("width","Ширина ×"),("sprinkler","Слот поливалки")))):
            col=tk.Frame(grid,bg=PANEL)
            col.grid(row=0,column=i,sticky="nsew",padx=(0,20))
            for key,title in items:
                line=tk.Frame(col,bg=PANEL)
                line.pack(fill="x",pady=3)
                label(line,title).pack(side="left")
                ttk.Entry(line,textvariable=v[key],width=7).pack(side="right")
                if key=="percent":
                    self.gauge=tk.Canvas(col,height=6,width=1,bg=SURFACE,highlightthickness=0)
                    self.gauge.pack(fill="x",pady=2)
                    self.gauge.bind("<Configure>",lambda e:self.draw())
            if i:check(col,"Зеркально",v["mirror"]).pack(anchor="w")
        self.preview=tk.Canvas(grid,width=202,height=146,bg="#191b1e",highlightthickness=0)
        self.preview.grid(row=0,column=2,sticky="ns")
        self.warning=label(self.card,"")
        self.warning.pack(fill="x",pady=(5,0))
        self.draw()

    def draw(self):
        if self.name is None:return
        if self.job:self.page.after_cancel(self.job)
        self.job=None
        v=self.vars[self.name]
        self.gauge.delete("all")
        try:p=max(0,min(100,float(v["percent"].get())))
        except ValueError:p=0
        self.gauge.create_rectangle(0,0,self.gauge.winfo_width()*p/100,6,fill="#ef5350",outline="")
        note="Сбор до первого лимита   ·   Слот 0 отключает поливалку"
        if not self.editor.data[self.name]["route"]:note="Путь пока недоступен. Выберите другое поле."
        elif not self.editor.data[self.name]["back"]:note="Нет обратного пути. После сбора персонаж останется на поле."
        self.warning.configure(text=note,fg=SOFT if note.startswith("Сбор") else "#ffb364")
        c=self.preview
        c.delete("all")
        for i in range(10,200,18):
            for j in range(10,145,18):c.create_oval(i,j,i+2,j+2,fill="#454b51",outline="")
        try:w=max(.1,min(5,float(v["width"].get().replace(",","."))))
        except ValueError:w=1
        pts=[(0,0)]
        for key in PATTERNS[v["pattern"].get()].split():
            x,y=pts[-1]
            dx=int("D" in key)-int("A" in key)
            pts.append((x+dx*(-1 if v["mirror"].get() else 1)*(w if len(key)==1 else 1),
                        y+int("S" in key)-int("W" in key)))
        xs,ys=zip(*pts)
        scale=min(166/max(.1,max(xs)-min(xs)),106/max(.1,max(ys)-min(ys)))
        pts=[(101+(x-(max(xs)+min(xs))/2)*scale,73+(y-(max(ys)+min(ys))/2)*scale) for x,y in pts]
        c.create_line(*pts,fill=BLUE,width=3,joinstyle="round")
        marker=c.create_oval(0,0,0,0,fill=INK,outline=BLUE,width=2)
        def animate(i):
            if c.winfo_viewable():
                j,t=divmod(i,16)
                x,y=[a+(b-a)*t/16 for a,b in zip(pts[j],pts[j+1])]
                c.coords(marker,x-5,y-5,x+5,y+5)
                i=(i+1)%(16*(len(pts)-1))
            self.job=self.page.after(40 if c.winfo_viewable() else 300,animate,i)
        animate(0)
