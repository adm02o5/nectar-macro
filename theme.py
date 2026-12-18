"""Nectar Macro — общие цвета, элементы управления и анимация."""
import math
from pathlib import Path
import tkinter as tk
from tkinter import ttk

BG, PANEL, INK, SOFT, GOLD = "#161719", "#212225", "#f6f5f2", "#b8b9bc", "#ffca60"
SURFACE, MINT, PURPLE = "#303135", "#ffca60", "#ffda88"


BLUE="#45464b"

def style(root):
    root.option_add("*highlightThickness",0)
    root.option_add("*Font", "Inter 10")
    root.option_add("*TCombobox*Listbox.background", SURFACE)
    root.option_add("*TCombobox*Listbox.foreground", INK)
    root.option_add("*TCombobox*Listbox.selectBackground", "#58472c")
    s=ttk.Style(root)
    s.theme_use("clam")
    s.configure(".",background=PANEL,foreground=INK,font="Inter 10",borderwidth=0)
    s.configure("TProgressbar",background=MINT,troughcolor=SURFACE,bordercolor=SURFACE,lightcolor=MINT,darkcolor=MINT)
    for name in ("TCombobox","TEntry","TButton"):
        s.configure(name,padding=6,background=SURFACE,fieldbackground=SURFACE,
                    arrowcolor=PURPLE,foreground=INK,insertcolor=INK,bordercolor=SURFACE,
                    lightcolor=SURFACE,darkcolor=SURFACE)
        s.map(name,background=[("active","#404146")],fieldbackground=[("readonly",SURFACE)],
              foreground=[("disabled",SOFT),("readonly",INK)],selectbackground=[("readonly",SURFACE)],
              selectforeground=[("readonly",INK)])
    s.configure("Vertical.TScrollbar",background="#424348",troughcolor=PANEL,arrowcolor=SOFT,
                bordercolor=PANEL,lightcolor=SURFACE,darkcolor=SURFACE)
    s.configure("Treeview",lightcolor=PANEL,darkcolor=PANEL,background=PANEL,foreground=INK,fieldbackground=PANEL,rowheight=40,bordercolor=PANEL)
    s.configure("Treeview.Heading",background=SURFACE,foreground=SOFT,padding=6,relief="flat")
    s.map("Treeview",background=[("selected","#413827")],foreground=[("selected",INK)])
    s.layout("TNotebook.Tab",[("Notebook.padding",{"sticky":"nswe","children":[("Notebook.label",{"sticky":"nswe"})]})])
    s.configure("TNotebook",background=BG,borderwidth=0,tabmargins=0,lightcolor=PANEL,darkcolor=PANEL,bordercolor=PANEL)
    s.configure("TNotebook.Tab",background=BG,foreground=SOFT,padding=(8,12),
                lightcolor=BG,darkcolor=BG,bordercolor=BG)
    s.map("TNotebook.Tab",padding=[("selected",(8,12))],expand=[("selected",(0,0,0,0))],background=[("selected",PANEL),("active",SURFACE)],
          foreground=[("selected",GOLD),("active",INK)])


def button(parent,title,action,color=SURFACE,fg=INK,animate=True):
    if color==GOLD: fg=BG
    b=tk.Button(parent,text=title,command=action,bg=color,fg=fg,font="Inter 10",
                activebackground=PURPLE if color==GOLD else "#48494d",activeforeground=fg,relief="flat",padx=12,pady=8,
                bd=0,highlightthickness=1,highlightbackground=parent["bg"],highlightcolor=GOLD,cursor="hand2")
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
    b.bind("<Enter>",lambda e:fade("#ffda88" if color==GOLD else "#525358" if color==BLUE else "#414247"))
    b.bind("<Leave>",lambda e:fade(color))
    return b


def brand(parent):
    c=tk.Canvas(parent,width=56,height=50,bg=BG,highlightthickness=0)
    c.pack(side="left")
    c.configure(width=42,height=28)
    c.avatar=tk.PhotoImage(file=str(Path(__file__).with_name("bubble-small.png")))
    c.avatar=c.avatar.zoom(3).subsample(4)
    c.create_image(19,19,image=c.avatar,tags="bee")
    parent.winfo_toplevel().iconphoto(True,tk.PhotoImage(file=str(Path(__file__).with_name("bubble.png"))))
    tk.Label(parent,text="Nectar Macro",font="Inter 15 bold",bg=BG,fg=INK).pack(side="left")


def underline(tabs):
    stripe=tk.Frame(tabs,bg=GOLD,height=2)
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
                stripe.place(x=round(xs[0]+(x0-xs[0])*(1-n/10)**3),y=40,width=xs[-1]-xs[0]+2)
                stripe.lift()
                tabs.motion_id=tabs.after(15,frame,n+1) if n<10 else None
            frame(1)
        tabs.motion_id=tabs.after_idle(locate)
    tabs.bind("<<NotebookTabChanged>>",slide)
    tabs.bind("<Map>",slide)
