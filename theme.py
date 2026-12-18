"""Nectar Macro — общие цвета, элементы управления и анимация."""
import math
from pathlib import Path
import tkinter as tk
from tkinter import ttk

BG, PANEL, INK, SOFT, GOLD = "#303235", "#222427", "#f4f6f8", "#bfc4cb", "#83c5ff"
SURFACE, MINT, PURPLE = "#383b40", "#61b7ff", "#b2d8fa"


BLUE="#1179cb"

def style(root):
    root.option_add("*highlightThickness",0)
    root.option_add("*Font", "Inter 10")
    root.option_add("*TCombobox*Listbox.background", SURFACE)
    root.option_add("*TCombobox*Listbox.foreground", INK)
    root.option_add("*TCombobox*Listbox.selectBackground", "#176aa8")
    s=ttk.Style(root)
    s.theme_use("clam")
    s.configure(".",background=PANEL,foreground=INK,font="Inter 10",borderwidth=0)
    s.configure("TProgressbar",background=MINT,troughcolor=SURFACE,bordercolor=SURFACE,lightcolor=MINT,darkcolor=MINT)
    for name in ("TCombobox","TEntry","TButton"):
        s.configure(name,padding=6,background=SURFACE,fieldbackground=SURFACE,
                    arrowcolor=PURPLE,foreground=INK,insertcolor=INK,bordercolor=SURFACE,
                    lightcolor=SURFACE,darkcolor=SURFACE)
        s.map(name,background=[("active","#485464")],fieldbackground=[("readonly",SURFACE)],
              foreground=[("disabled",SOFT),("readonly",INK)],selectbackground=[("readonly",SURFACE)],
              selectforeground=[("readonly",INK)])
    s.configure("Vertical.TScrollbar",background="#52585f",troughcolor=PANEL,arrowcolor=SOFT,
                bordercolor=PANEL,lightcolor=SURFACE,darkcolor=SURFACE)
    s.configure("Treeview",lightcolor=PANEL,darkcolor=PANEL,background=PANEL,foreground=INK,fieldbackground=PANEL,rowheight=38,bordercolor=PANEL)
    s.configure("Treeview.Heading",background=SURFACE,foreground=SOFT,padding=6,relief="flat")
    s.map("Treeview",background=[("selected","#184c76")],foreground=[("selected","white")])
    s.layout("TNotebook.Tab",[("Notebook.padding",{"sticky":"nswe","children":[("Notebook.label",{"sticky":"nswe"})]})])
    s.configure("TNotebook",background=BG,borderwidth=0,tabmargins=0,lightcolor=PANEL,darkcolor=PANEL,bordercolor=PANEL)
    s.configure("TNotebook.Tab",background=BG,foreground=SOFT,padding=(8,10),
                lightcolor=BG,darkcolor=BG,bordercolor=BG)
    s.map("TNotebook.Tab",expand=[("selected",(0,0,0,0))],background=[("selected",PANEL),("active",SURFACE)],
          foreground=[("selected",GOLD),("active",INK)])


def button(parent,title,action,color=SURFACE,fg=INK,animate=True):
    b=tk.Button(parent,text=title,command=action,bg=color,fg=fg,font="Inter 10 bold",
                activebackground=PURPLE,activeforeground=BG,relief="flat",padx=14,pady=8,
                bd=0,highlightthickness=0,cursor="hand2")
    b.pack(side="left",padx=(0,8))
    if not animate:return b
    def fade(target):
        if getattr(b,"timer",None):
            b.after_cancel(b.timer)
        start=b.winfo_rgb(b["bg"])
        end=b.winfo_rgb(target)
        def step(i):
            b.configure(bg="#"+"".join(f"{round((a+(z-a)*i/6)/257):02x}" for a,z in zip(start,end)))
            b.timer=b.after(16,step,i+1) if i<6 else None
        step(1)
    b.bind("<Enter>",lambda e:fade("#98d2ff" if color==GOLD else "#2496ed" if color==BLUE else "#465d77"))
    b.bind("<Leave>",lambda e:fade(color))
    return b


def brand(parent):
    c=tk.Canvas(parent,width=56,height=50,bg=BG,highlightthickness=0)
    c.pack(side="left")
    c.configure(width=42,height=38)
    c.avatar=tk.PhotoImage(file=str(Path(__file__).with_name("bubble-small.png")))
    c.avatar=c.avatar.subsample(2)
    c.create_image(19,19,image=c.avatar,tags="bee")
    parent.winfo_toplevel().iconphoto(True,tk.PhotoImage(file=str(Path(__file__).with_name("bubble.png"))))
    def tick(n=0):
        if c.winfo_viewable():
            c.move("bee",0,round(2*math.sin(n/6))-round(2*math.sin((n-1)/6)))
            n+=1
        c.after(65,tick,n)
    tick()
    tk.Label(parent,text="Nectar Macro",font="Inter 13 bold",bg=BG,fg=INK).pack(side="left")


def underline(tabs):
    stripe=tk.Frame(tabs,bg=GOLD,height=3)
    def slide(event=None):
        if getattr(tabs,"motion_id",None):
            tabs.after_cancel(tabs.motion_id)
        def locate():
            if not tabs.winfo_viewable():return
            active=tabs.index("current")
            def hit(x):
                try:return tabs.index(f"@{x},22")==active
                except tk.TclError:return False
            xs=[x for x in range(0,tabs.winfo_width(),3) if hit(x)]
            if not xs:return
            x0=stripe.winfo_x()
            def frame(n):
                stripe.place(x=round(xs[0]+(x0-xs[0])*(1-n/10)**3),y=0,width=xs[-1]-xs[0]+2)
                stripe.lift()
                tabs.motion_id=tabs.after(15,frame,n+1) if n<10 else None
            frame(1)
        tabs.motion_id=tabs.after_idle(locate)
    tabs.bind("<<NotebookTabChanged>>",slide)
    tabs.bind("<Map>",slide)
