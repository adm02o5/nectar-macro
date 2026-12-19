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
        self.page=tk.Frame(tabs,bg=BG,padx=0,pady=0)
        tabs.insert(0,self.page,text="Сбор")
        rail=tk.Frame(self.page,bg=BG)
        rail.pack(side="left",fill="y",padx=(0,12))
        for glyph,action in (("＋",self.add),("↑",lambda:self.move(-1)),("↓",lambda:self.move(1)),
                             ("✎",self.edit)):
            titles={"＋":"Добавить выбранное поле","↑":"Переместить выше","↓":"Переместить ниже",
                    "✎":"Настройки поля"}
            self.rail_button(rail,glyph,titles[glyph],action)
        self.card=tk.Frame(self.page,bg=PANEL,padx=16,pady=16)
        self.card.pack(fill="x")
        row=tk.Frame(self.page,bg=BG)
        row.pack(fill="x",pady=8)
        label(row,"Очередь полей",INK,True).pack(side="left")
        self.stamps=Stamps(self.page,FIELDS)
        self.extra=FieldPicker(row,self.stamps)
        button(row,"Добавить",self.add).pack_configure(side="right",padx=0)
        self.extra.pack(side="right",padx=8)
        bottom=tk.Frame(self.page,bg=PANEL,padx=12,pady=8)
        bottom.pack(side="bottom",fill="x",pady=(8,0))
        label(bottom,"Улей").pack(side="left")
        self.hive=ttk.Combobox(bottom,textvariable=app.fields["hive"],values=["Авто",*range(1,7)],
                     state="readonly",width=7)
        self.hive.pack(side="left",padx=8)
        tk.Label(bottom,textvariable=app.slot_label,bg=PANEL,fg=GOLD).pack(side="left")
        button(bottom,"Настройки поля",self.edit).pack_configure(side="right",padx=12)
        self.queue=ttk.Treeview(self.page,columns=("pattern","minutes","limit","back","remove"),
                                show="tree headings",height=2,selectmode="browse")
        for key,title,width in zip(("#0",*self.queue["columns"]),("Поле","Схема движения","Время","Рюкзак","Возврат"),(245,144,82,82,135)):
            self.queue.heading(key,text=title,anchor="w")
            self.queue.column(key,width=width,anchor="w")
        self.queue.heading("remove",text="Убрать",anchor="center")
        self.queue.column("remove",width=76,minwidth=76,stretch=False,anchor="center")
        scroll=ttk.Scrollbar(self.page,command=self.queue.yview)
        scroll.pack(side="right",fill="y")
        self.queue.configure(yscrollcommand=scroll.set)
        self.queue.pack(fill="both",expand=True)
        self.queue.bind("<<TreeviewSelect>>",self.select)
        self.queue.bind("<Button-1>",self.row_action)
        self.queue.bind("<Double-1>",self.double_action)
        self.queue.bind("<Motion>",lambda e:self.queue.configure(
            cursor="hand2" if self.remove_target(e) else ""))
        self.queue.bind("<Delete>",lambda e:self.remove())
        self.name=None
        self.job=None
        self.pending=None
        for name in FIELDS:
            for key in ("enabled","order"):
                self.vars[name][key].trace_add("write",self.schedule)
        for key in ("minutes","percent","pattern","mirror","width"):
            self.vars[FIELDS[0]][key].trace_add("write",self.schedule)
        self.refresh()

    def rail_button(self,rail,glyph,title,action):
        icon=tk.Canvas(rail,width=44,height=44,bg=BG,highlightthickness=0,cursor="hand2",takefocus=True)
        icon.pack(pady=(0,4))
        ring=icon.create_rectangle(2,2,42,42,fill=SURFACE,outline="")
        icon.create_text(22,21,text=glyph,font="Inter 15",fill=INK)
        tip=tk.Label(self.page,text=title,bg="#121519",fg=INK,padx=12,pady=8)
        def enter(event):
            icon.itemconfigure(ring,fill="#494a4d")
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
            data=(f"  {i+1}     {n}",v["pattern"].get(),"Без лимита" if v["minutes"].get().replace(",",".") in ("0","0.0") else v["minutes"].get()+" мин",
                  v["percent"].get()+"%","К улью" if self.editor.data[n]["back"] else "Нет пути","−")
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
        if self.job:self.page.after_cancel(self.job)
        self.job=None
        self.name=name
        for child in self.card.winfo_children():child.destroy()
        if not name:
            label(self.card,"Выберите поле и нажмите «Добавить».",INK).pack()
            return
        v=self.vars[name]
        grid=tk.Frame(self.card,bg=PANEL)
        grid.pack(fill="x")
        grid.columnconfigure((1,2),weight=1,uniform="control")
        field=tk.Frame(grid,bg=PANEL)
        field.grid(row=0,column=0,sticky="nsew",padx=(0,20))
        label(field,"Поле",INK,True).pack(anchor="w",pady=(0,8))
        self.choice=FieldPicker(field,self.stamps,FIELDS)
        self.choice.featured=True
        self.choice.configure(compound="top",anchor="center",font="Inter 11",width=196,height=144,padx=0)
        self.choice.set(name)
        self.choice.pack(fill="both",expand=True)
        self.choice.bind("<<ComboboxSelected>>",self.replace)
        for i,items in enumerate(((("minutes","Минуты"),("percent","Рюкзак, %"),("rounds","Круги"),("repeat","Повторы")),
                                  (("step","Шаг, с"),("width","Ширина ×"),("sprinkler","Слот поливалки")))):
            col=tk.Frame(grid,bg=PANEL)
            col.grid(row=0,column=i+1,sticky="nsew",padx=(0,20))
            label(col,("Лимиты сбора","Движение")[i],INK,True).pack(anchor="w",pady=(0,4))
            for key,title in items:
                line=tk.Frame(col,bg=PANEL)
                line.pack(fill="x",pady=4)
                label(line,title).pack(side="left")
                ttk.Entry(line,textvariable=v[key],width=6).pack(side="right")
                if key=="percent":
                    self.gauge=tk.Canvas(col,height=4,width=1,bg=SURFACE,highlightthickness=0)
                    self.gauge.place(in_=line,relx=0,rely=1,anchor="sw",relwidth=.48)
                    self.gauge.bind("<Configure>",lambda e:self.draw())
            if i:check(col,"Отразить маршрут",v["mirror"]).pack(anchor="w")
        chart=tk.Frame(grid,bg=PANEL)
        chart.grid(row=0,column=3,sticky="nsew")
        ttk.Combobox(chart,textvariable=v["pattern"],values=list(PATTERNS),state="readonly",width=18).pack(fill="x",pady=(0,8))
        self.preview=tk.Canvas(chart,width=224,height=144,bg=BG,highlightthickness=0)
        self.preview.pack(fill="both",expand=True)
        self.preview.bind("<Configure>",lambda e:self.draw())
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
        self.gauge.create_rectangle(0,0,self.gauge.winfo_width()*p/100,4,fill=GOLD,outline="")
        note="Настройки общие для всех полей   ·   0 отключает лимит минут, кругов или поливалку"
        if not self.editor.data[self.name]["route"]:note="Путь пока недоступен. Выберите другое поле."
        elif not self.editor.data[self.name]["back"]:note="Нет обратного пути. После сбора персонаж останется на поле."
        self.warning.configure(text=note,fg=SOFT if note.startswith("0 ") else "#ffb364")
        c=self.preview
        c.delete("all")
        cw,ch=c.winfo_width(),c.winfo_height()
        for i in range(12,cw,20):
            for j in range(12,ch,20):c.create_oval(i,j,i+2,j+2,fill="#454b51",outline="")
        try:w=max(.1,min(5,float(v["width"].get().replace(",","."))))
        except ValueError:w=1
        pts=[(0,0)]
        for key in PATTERNS[v["pattern"].get()].split():
            x,y=pts[-1]
            dx=int("D" in key)-int("A" in key)
            pts.append((x+dx*(-1 if v["mirror"].get() else 1)*(w if len(key)==1 else 1),
                        y+int("S" in key)-int("W" in key)))
        xs,ys=zip(*pts)
        scale=min((cw-56)/max(.1,max(xs)-min(xs)),(ch-40)/max(.1,max(ys)-min(ys)))
        pts=[(cw/2+(x-(max(xs)+min(xs))/2)*scale,ch/2+(y-(max(ys)+min(ys))/2)*scale) for x,y in pts]
        c.create_line(*pts,fill=GOLD,width=3,joinstyle="round",capstyle="round")
        for a,b in zip(pts,pts[1:]):
            if a!=b:
                mid=tuple((u+v)/2 for u,v in zip(a,b))
                c.create_line(*a,*mid,fill=GOLD,width=2,arrow="last",arrowshape=(7,8,4))
                break
        x,y=pts[0]
        c.create_oval(x-5,y-5,x+5,y+5,fill=BG,outline=GOLD,width=2)
        marker=c.create_oval(x-3,y-3,x+3,y+3,fill=INK,outline="")
        def animate(i):
            if not c.winfo_exists():return
            j,t=divmod(i,12)
            if j>=len(pts)-1:
                self.job=None
                return
            x,y=[a+(b-a)*t/12 for a,b in zip(pts[j],pts[j+1])]
            c.coords(marker,x-4,y-4,x+4,y+4)
            self.job=self.page.after(24,animate,i+1)
        if c.winfo_viewable():animate(0)
