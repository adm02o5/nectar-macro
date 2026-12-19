"""Local Bee Swarm field stamps. Sources are listed in stamps/SOURCES.txt."""
from pathlib import Path
import tkinter as tk
from tkinter import ttk
from theme import BG, PANEL, INK, SOFT, BLUE, SURFACE

ROOT = Path(__file__).with_name("stamps")


class Stamps:
    def __init__(self, parent, fields):
        self.parent = parent
        self.fields = fields
        self.large = {}
        self.small = {}
        self.panel = None
        for name in fields:
            filename = name.lower().replace(" ", "_") + ".png"
            image = tk.PhotoImage(master=parent, file=str(ROOT / filename))
            self.large[name] = image
            self.small[name] = image.subsample(3)

    def close(self, event=None):
        if self.panel is not None:
            self.parent.winfo_toplevel().unbind("<ButtonPress-1>", self.outside_id)
            self.panel.destroy()
            self.panel = None

    def open(self, picker):
        self.close()
        if not picker.values:
            return
        host = self.parent
        panel = self.panel = tk.Frame(host, bg=SURFACE, padx=1, pady=1)
        w, h = 264, min(5,len(picker.values))*40+6
        x = picker.winfo_rootx()-host.winfo_rootx()
        y = picker.winfo_rooty()-host.winfo_rooty()
        below = y+picker.winfo_height()+4
        top = below if below+h <= host.winfo_height() else y-h-4
        panel.place(x=max(0,min(x,host.winfo_width()-w)), y=max(0,top), width=w, height=h)
        panel.lift()
        tree=ttk.Treeview(panel,show="tree",selectmode="browse",cursor="hand2")
        tree.column("#0",width=w-24)
        bar=ttk.Scrollbar(panel,command=tree.yview)
        bar.pack(side="right",fill="y")
        tree.configure(yscrollcommand=bar.set)
        tree.pack(fill="both",expand=True)
        for name in picker.values:
            tree.insert("","end",iid=name,text="  "+name,image=self.small[name])
        current=picker.get()
        tree.selection_set(current)
        tree.focus(current)
        tree.focus_set()
        tree.after_idle(lambda: tree.see(current))

        def select(event):
            name=tree.focus() if event.keysym=="Return" else tree.identify_row(event.y)
            if name in picker.values:
                self.close()
                picker.set(name)
                picker.focus_set()
                picker.event_generate("<<ComboboxSelected>>")
            return "break"

        def outside(event):
            if self.panel is panel and not str(event.widget).startswith(str(panel)+".") and event.widget!=panel:
                self.close()

        self.outside_id=host.winfo_toplevel().bind("<ButtonPress-1>",outside,add="+")
        tree.bind("<ButtonRelease-1>",select)
        tree.bind("<Return>",select)
        panel.bind("<Escape>",self.close)
        tree.bind("<Escape>",self.close)
        tree.bind("<FocusOut>",self.close)
        for key,delta in (("<Button-4>",-1),("<Button-5>",1)):
            tree.bind(key,lambda e,d=delta:(tree.yview_scroll(d,"units"),"break")[1])


class FieldPicker(tk.Button):
    def __init__(self, parent, stamps, values=()):
        self.stamps=stamps
        self.values=values
        self.value=""
        super().__init__(parent, compound="left", anchor="w", cursor="hand2", relief="flat",
                         bg=SURFACE, fg=INK, activebackground=BLUE, activeforeground=INK,
                         padx=6,pady=1,bd=0,command=lambda:stamps.open(self))
        self.bind("<Return>",lambda e:self.invoke())

    def get(self):
        return self.value

    def set(self, name):
        self.value=name
        self.configure(image=(self.stamps.large if getattr(self,"featured",False) else self.stamps.small).get(name,""),text="  "+name+"    ▾" if name else "Все поля добавлены",
                       state="normal" if name else "disabled")
