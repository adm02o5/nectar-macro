from updater import DATA
import copy
import natro_routes
import json
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from plans import ROOT, FIELD, GROUPS, PATTERNS, defaults, active, validate

from theme import INK,SOFT,PANEL,BG,GOLD
FILE=DATA/"plans.json"


def label(parent,text,color=SOFT):
    return tk.Label(parent,text=text,bg=PANEL,fg=color,anchor="w")


def check(parent,text,var):
    return tk.Checkbutton(parent,text=text,variable=var,bg=PANEL,fg=INK,selectcolor=BG,
                          activebackground=PANEL,activeforeground=GOLD,anchor="w")


SHARED = ("pattern","step","percent","minutes","rounds","mirror","width","sprinkler","repeat")


class Editor:
    def __init__(self,parent,cfg):
        self.route_mode = tk.StringVar(value=cfg.get("route_mode","Nectar"))
        self.data=defaults(cfg)
        if FILE.exists():
            for n,t in json.loads(FILE.read_text(encoding="utf-8")).items():
                if n in self.data:
                    if not t.get("route") and not t.get("enabled") and self.data[n]["route"]:
                        t={k:v for k,v in t.items() if k not in ("route","back")}
                    self.data[n].update(t)
        # Seed the common settings from the first queued field on migration.
        source = (active(self.data, True) or GROUPS[FIELD])[0]
        shared = {}
        for k in SHARED:
            value = self.data[source][k]
            shared[k] = tk.BooleanVar(value=value) if isinstance(value,bool) else tk.StringVar(value=str(value))
        self.vars={}
        self.pages={}
        self.icons={}
        self.thumbs={}
        for group,names in GROUPS.items():
            for n in names:
                key="planter" if group=="Кашпо" else n.lower().replace(" ","_")
                path=ROOT/("stamps" if group==FIELD else "task_icons")/(key+".png")
                img=tk.PhotoImage(master=parent,file=str(path))
                self.icons[n]=img.subsample(2) if group==FIELD else img
                self.thumbs[n]=img.subsample(3 if group==FIELD else 2)
        for group,names in GROUPS.items():
            body=tk.Frame(parent,bg=PANEL,padx=12,pady=10)
            parent.add(body,text=group)
            side=tk.Frame(body,bg=PANEL)
            side.pack(side="left",fill="y",padx=(0,16))
            label(side,"Двойной клик • вкл / выкл").pack(fill="x",pady=4)
            listing=ttk.Treeview(side,show="tree",selectmode="browse",height=9)
            listing.column("#0",width=253,minwidth=200)
            listing.tag_configure("enabled",foreground=GOLD)
            listing.tag_configure("disabled",foreground=SOFT)
            bar=ttk.Scrollbar(side,command=listing.yview)
            bar.pack(side="right",fill="y")
            listing.configure(yscrollcommand=bar.set)
            listing.pack(fill="both",expand=True)
            pane=tk.Frame(body,bg=PANEL)
            pane.pack(side="left",fill="both",expand=True)
            self.pages[group]=listing,pane
            for name in names:
                self.vars[name]={k:(tk.BooleanVar(value=v) if type(v)==bool else
                                    tk.StringVar(value=str(v))) for k,v in self.data[name].items()
                                    if k not in ("route","back")}
                if group == FIELD:
                    self.vars[name].update(shared)
                listing.insert("","end",iid=name,image=self.thumbs[name])
                self.vars[name]["enabled"].trace_add("write",lambda *a,g=group,n=name:self.refresh(g,n))
                self.refresh(group,name)
            listing.bind("<<TreeviewSelect>>",lambda e,g=group:self.show(g))
            listing.bind("<Double-1>",lambda e,g=group:self.toggle(g))
            listing.selection_set(names[0])
            self.show(group)

    def toggle(self,g):
        box,_=self.pages[g]
        if box.selection():
            var=self.vars[box.selection()[0]]["enabled"]
            var.set(not var.get())

    def refresh(self,g,n):
        box,_=self.pages[g]
        on=self.vars[n]["enabled"].get()
        path=self.data[n]["route"]
        box.item(n,text=(" ✓ " if on else "  ")+n+("   !" if not path else ""),
                 tags=("enabled" if on else "disabled",))

    def show(self,g):
        box,pane=self.pages[g]
        if not box.selection():
            return
        n=box.selection()[0]
        v=self.vars[n]
        for widget in pane.winfo_children():
            widget.destroy()
        head=tk.Frame(pane,bg=PANEL)
        head.pack(fill="x")
        tk.Label(head,image=self.icons[n],bg=PANEL,bd=0).pack(side="left",padx=(0,8))
        label(head,n,GOLD).pack(side="left")
        check(head,"Включено",v["enabled"]).pack(side="right")
        grid=tk.Frame(pane,bg=PANEL)
        grid.pack(fill="x",pady=4)
        grid.columnconfigure((1,3),weight=1)
        def entry(i,key,title,options=None):
            r,c=i//2,(i%2)*2
            label(grid,title).grid(row=r,column=c,sticky="w",padx=(0,6),pady=4)
            kw=dict(textvariable=v[key],width=13)
            w=ttk.Combobox(grid,values=options,state="readonly",**kw) if options else ttk.Entry(grid,**kw)
            w.grid(row=r,column=c+1,sticky="ew",padx=(0,12))
        entry(0,"order","Порядок")
        entry(1,"pattern","Паттерн",list(PATTERNS))
        entry(2,"step","Шаг, с")
        if g==FIELD:
            entry(3,"percent","Рюкзак, %")
            entry(4,"minutes","Минуты")
            entry(5,"rounds","Круги")
            entry(6,"repeat","Визитов подряд")
            entry(7,"width","Ширина ×")
            entry(8,"sprinkler","Спринклер¹",list(range(8)))
            check(grid,"Зеркально",v["mirror"]).grid(row=4,column=2,columnspan=2,sticky="w")
            label(pane,"Настройки сбора общие для всех полей. Порядок и включение задаются отдельно.").pack(fill="x")
        else:
            entry(3,"duration","Сбор на месте, с")
            entry(4,"interval","Интервал, мин")
            entry(5,"delay","От старта, мин")
            entry(6,"action","По прибытии",["—","E",*"1234567"])
            check(grid,"Прервать сбор",v["interrupt"]).grid(row=3,column=2,columnspan=2,sticky="w")
            row=tk.Frame(pane,bg=PANEL)
            row.pack(fill="x")
            def pick():
                path=filedialog.askopenfilename(filetypes=[("PNG","*.png")])
                if path:
                    v["image"].set(path)
            ttk.Button(row,text="PNG события…",command=pick).pack(side="left")
            ttk.Entry(row,textvariable=v["image"]).pack(side="left",fill="x",expand=True)
            ttk.Button(row,text="Очистить",command=lambda:v["image"].set("")).pack(side="right")
            label(pane,"В Natro PNG проверяется после прибытия, перед действием." if
                  self.route_mode.get()!="Nectar" and n in natro_routes.TASK else
                  "Без PNG — по таймеру. С PNG — по совпадению после интервала.").pack(fill="x")
        item=self.data[n]
        if self.route_mode.get()!="Nectar" and (g==FIELD or n in natro_routes.TASK):
            note="Маршрут Natro • требует проверки в игре."
        elif not item["route"]:
            note="Путь пока недоступен. Оставьте задачу выключенной."
        elif g==FIELD and not item["back"]:
            note="Обратного пути нет. После сбора персонаж останется на поле."
        else:
            note="Путь загружен. Команды движения защищены от случайных изменений."
        label(pane,note,SOFT).pack(fill="x",pady=12)

    def snapshot(self):
        plan=copy.deepcopy(self.data)
        limits={"order":(1,999),"step":(.05,5),"percent":(1,100),"minutes":(.1,1440),
                "rounds":(0,10000),"repeat":(1,100),"width":(.1,5),"sprinkler":(0,7),
                "duration":(0,3600),"interval":(1,10080),"delay":(0,10080)}
        for n,t in plan.items():
            # Routes stay in the original plan, outside editable Tk variables.
            for k,var in self.vars[n].items():
                raw=var.get()
                try:
                    if k in limits:
                        x=(float if k in ("step","width","minutes") else int)(raw.replace(",","."))
                        lo,hi=limits[k]
                        if not lo<=x<=hi and not (k=="minutes" and x==0):
                            raise ValueError(("0 или " if k=="minutes" else "") + f"{lo} … {hi}")
                        t[k]=x
                    else:
                        t[k]=raw
                except ValueError as exc:
                    raise ValueError(f"{n} • {k} • {exc}") from None
        return plan

    def save(self,plan):
        tmp=FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(plan,ensure_ascii=True,indent=2))
        tmp.replace(FILE)
        self.data=plan

    def preview(self):
        try:
            plan=natro_routes.prepare(dict(plan=self.snapshot(),route_mode=self.route_mode.get()))["plan"]
            fields=active(plan,True)
            tasks=active(plan,False)
            text="Поля по порядку\n"+" → ".join(f"{n} ×{plan[n]['repeat']}" for n in fields)
            text+="\n\nЗадачи\n"+"\n".join(f"{n}  ·  {plan[n]['interval']} мин"+("  ·  PNG" if plan[n]["image"] else "") for n in tasks)
            missing=[n for n in fields+tasks if not plan[n]["route"]]
            if missing:
                text+="\n\nНет маршрута\n"+", ".join(missing)
            else:
                validate(plan)
                text+="\n\nФормат проверен. Траектории требуют проверки в игре."
            messagebox.showinfo("План без запуска",text)
        except ValueError as exc:
            messagebox.showerror("Проверка",str(exc))
