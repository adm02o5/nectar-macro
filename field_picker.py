"""Local Bee Swarm field stamps. Sources are listed in stamps/SOURCES.txt."""
from pathlib import Path
import tkinter as tk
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
            self.panel.destroy()
            self.panel = None

    def open(self, picker):
        self.close()
        panel = self.panel = tk.Frame(self.parent, bg=PANEL, padx=10, pady=8)
        panel.place(x=0, y=0, relwidth=1, relheight=1)
        panel.lift()
        panel.bind("<Escape>", self.close)
        panel.focus_set()
        title = "Выберите поле" if len(picker.values)==len(self.fields) else "Выберите поле для добавления"
        tk.Label(panel, text=title, bg=PANEL, fg=INK, font="Inter 12 bold").grid(
            row=0, column=0, columnspan=4, sticky="w", padx=6)
        tk.Button(panel, text="Закрыть   Esc", command=self.close, bg=SURFACE,
                  fg=INK, relief="flat", cursor="hand2").grid(row=0,column=4,columnspan=2,sticky="e")
        for i in range(6):
            panel.columnconfigure(i, weight=1, uniform="stamp")
        for i in range(1,4):
            panel.rowconfigure(i, weight=1, uniform="line")
        def select(name):
            self.close()
            picker.set(name)
            picker.focus_set()
            picker.event_generate("<<ComboboxSelected>>")
        for i,name in enumerate(self.fields):
            available = name in picker.values
            tile = tk.Button(panel, image=self.large[name], text=name if available else "В очереди",
                             compound="top", font="Inter 9", relief="flat", bd=0,
                             bg="#514128" if picker.get()==name else BG, fg=INK,
                             activebackground=BLUE, activeforeground=INK, disabledforeground=SOFT,
                             command=lambda n=name:select(n), cursor="hand2" if available else "",
                             state="normal" if available else "disabled")
            tile.grid(row=i//6+1,column=i%6,padx=4,pady=4,sticky="nsew")
            if available:
                base=tile["bg"]
                tile.bind("<Enter>",lambda e:e.widget.configure(bg="#424347"))
                tile.bind("<Leave>",lambda e,b=base:e.widget.configure(bg=b))
                tile.bind("<Escape>",self.close)
                tile.bind("<Return>",lambda e:e.widget.invoke())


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
