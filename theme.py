"""Nectar Macro — общие цвета и элементы управления."""
from pathlib import Path
import tkinter as tk
from tkinter import ttk

# Warm graphite and one honey accent; reserve green/red for state.
BG, PANEL, INK, SOFT, GOLD = "#181613", "#24211d", "#f5f0e7", "#c5bcae", "#ffcd69"
SURFACE, MINT, PURPLE = "#342e27", "#ffcd69", "#ffda89"
LINE, BLUE = "#453c31", "#474036"
GREEN, ERROR, DARK_GOLD = "#a6d4ac", "#ffac94", "#261d0d"


def text(parent, value="", *, variable=None, size=10, bold=False, fg=SOFT, **kw):
    return tk.Label(parent, text=value, textvariable=variable, bg=parent["bg"],
                    fg=fg, font=("Inter", size, "bold" if bold else "normal"),
                    justify="left", anchor="w", **kw)


def card(parent, *, pad=12):
    return tk.Frame(parent, bg=PANEL, padx=pad, pady=pad,
                    highlightthickness=1, highlightbackground=LINE)


def action(parent, title, command, *, primary=False, danger=False):
    return ttk.Button(parent, text=title, command=command,
                      style="Primary.TButton" if primary else "Stop.TButton" if danger else "TButton")


def style(root):
    root.option_add("*highlightThickness",0)
    root.option_add("*Font", "Inter 10")
    root.option_add("*TCombobox*Listbox.background", SURFACE)
    root.option_add("*TCombobox*Listbox.foreground", INK)
    root.option_add("*TCombobox*Listbox.selectBackground", "#58472c")
    s=ttk.Style(root)
    s.theme_use("clam")
    s.configure(".",background=PANEL,foreground=INK,font="Inter 10",borderwidth=0)
    s.configure("TProgressbar",background=MINT,troughcolor=SURFACE,bordercolor=SURFACE,lightcolor=MINT,darkcolor=MINT, thickness=7)
    for name in ("TCombobox","TEntry","TButton"):
        s.configure(name,padding=(8,6),background=SURFACE,fieldbackground=SURFACE,
                    arrowcolor=PURPLE,foreground=INK,insertcolor=INK,bordercolor=SURFACE,
                    lightcolor=SURFACE,darkcolor=SURFACE)
        s.map(name,background=[("active","#494036")],fieldbackground=[("readonly",SURFACE)],
              foreground=[("disabled",SOFT),("readonly",INK)],selectbackground=[("readonly",SURFACE)],
              selectforeground=[("readonly",INK)])
    s.configure("Compact.TEntry", padding=(6,3))
    s.configure("Compact.TCombobox", padding=(6,3))
    s.configure("Primary.TButton", background=GOLD, foreground=DARK_GOLD,
                font="Inter 10 bold", padding=(15,7), lightcolor=GOLD, darkcolor=GOLD, bordercolor=GOLD)
    s.map("Primary.TButton", background=[("disabled",SURFACE),("active",PURPLE)],
          foreground=[("disabled",SOFT)])
    s.configure("Stop.TButton", foreground=ERROR)
    s.configure("Vertical.TScrollbar",background=BLUE,troughcolor=PANEL,arrowcolor=SOFT,
                bordercolor=PANEL,lightcolor=SURFACE,darkcolor=SURFACE)
    s.configure("Treeview",lightcolor=PANEL,darkcolor=PANEL,background=PANEL,foreground=INK,fieldbackground=PANEL,rowheight=40,bordercolor=PANEL)
    s.configure("Treeview.Heading",background=SURFACE,foreground=SOFT,padding=(6,8),relief="flat")
    s.configure("Queue.Treeview",rowheight=37)
    s.configure("Queue.Treeview.Heading",padding=(4,8))
    s.map("Treeview",background=[("selected","#453921")],foreground=[("selected",INK)])
    s.layout("TNotebook.Tab",[("Notebook.padding",{"sticky":"nswe","children":[("Notebook.label",{"sticky":"nswe"})]})])
    s.configure("TNotebook",background=BG,borderwidth=0,tabmargins=0,lightcolor=PANEL,darkcolor=PANEL,bordercolor=PANEL)
    s.configure("TNotebook.Tab",background=BG,foreground=SOFT,padding=(8,9),
                lightcolor=BG,darkcolor=BG,bordercolor=BG)
    s.map("TNotebook.Tab",padding=[("selected",(8,9))],expand=[("selected",(0,0,0,0))],background=[("selected",PANEL),("active",SURFACE)],
          foreground=[("selected",GOLD),("active",INK)])


def button(parent,title,action,color=SURFACE,fg=INK,animate=True):
    if color==GOLD:
        fg=DARK_GOLD
    b=tk.Button(parent,text=title,command=action,bg=color,fg=fg,font="Inter 10",
                activebackground=(PURPLE if color==GOLD else "#504437") if animate else color,
                activeforeground=fg,relief="flat",padx=12,pady=7,bd=0,
                highlightthickness=1,highlightbackground=parent["bg"],
                highlightcolor=GOLD,cursor="hand2")
    b.pack(side="left",padx=(0,8))
    return b


def brand(parent):
    folder=Path(__file__).parent
    glyph=tk.Label(parent,bg=parent["bg"],bd=0)
    glyph.avatar=tk.PhotoImage(file=str(folder/"bubble-small.png"))
    glyph.configure(image=glyph.avatar)
    glyph.pack(side="left",padx=(0,10))
    parent.winfo_toplevel().iconphoto(True,tk.PhotoImage(file=str(folder/"bubble.png")))
    title=tk.Frame(parent,bg=parent["bg"])
    title.pack(side="left")
    text(title,"Nectar Macro",size=17,bold=True,fg=INK).pack(anchor="w")
    text(title,"Bee Swarm Simulator  ·  Windows",size=9).pack(anchor="w")
