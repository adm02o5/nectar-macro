"""Read-only live view. A single worker samples only the private display."""
import os
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk

import cv2
import vision

from theme import PANEL,INK,SOFT,GOLD,MINT,PURPLE

BG="#181a1d"
def sample(session, size):
    env = session.env.copy()
    display = env.get("WAYLAND_DISPLAY")
    if (not display or display == os.environ.get("WAYLAND_DISPLAY", "wayland-0")
            or not session.address.is_socket()):
        raise RuntimeError("Нет подключения к игровому дисплею")
    env.pop("WAYLAND_SOCKET", None)
    frame = vision.capture("", env)
    height, width = frame.shape[:2]
    scale = min(size[0] / width, size[1] / height, 1)
    target = max(1, round(width * scale)), max(1, round(height * scale))
    if target != (width, height):
        frame = cv2.resize(frame, target, interpolation=cv2.INTER_AREA)
    return cv2.imencode(".ppm", frame)[1].tobytes(), f"{width} × {height}"


class Live:
    def __init__(self, app, tabs):
        self.app = app
        self.popup = None
        self.canvas = None
        self.photo = None
        self.inflight = False
        self.first = True
        self.visible = False
        self.results = queue.Queue(maxsize=1)
        self.next_at = 0
        self.note = tk.StringVar(value="Ожидание игры")
        self.page = tk.Frame(tabs, bg=PANEL)
        tabs.insert(0, self.page, text="Главная")
        self.small = self.build(self.page, False)
        app.after(100, self.tick)

    def build(self, host, large):
        app=self.app
        side=tk.Frame(host,bg=PANEL,padx=20,pady=10)
        side.pack(side="right",fill="y")
        def line(text="",color=SOFT,font="Inter 10",var=None):
            tk.Label(side,text=text,textvariable=var,font=font,bg=PANEL,fg=color,
                     justify="left",anchor="w",wraplength=307).pack(fill="x",pady=3)
        if large:
            line("Nectar Macro",GOLD,"Inter 16 bold")
            line(var=app.status,color=MINT)
            line(var=app.percent)
            ttk.Button(side,text="Вернуться в панель  Esc",command=self.shrink).pack(fill="x",pady=8)
            ttk.Button(side,text="Пауза  F2",command=app.pause).pack(fill="x",pady=6)
            ttk.Button(side,text="Стоп  F3",command=app.stop).pack(fill="x")
        else:
            side.pack_forget()
        foot=tk.Frame(host,bg=BG,padx=10,pady=7)
        foot.pack(side="bottom",fill="x")
        if not large:
            self.toggle_btn=ttk.Button(foot,text="Показать игру",command=self.toggle)
            self.toggle_btn.pack(side="right")
        if not large:
            ttk.Button(foot,text="На весь экран",command=self.expand).pack(side="right",padx=6)
        tk.Label(foot,textvariable=self.note,bg=BG,fg=MINT,font="Inter 9").pack(side="left")
        canvas = tk.Canvas(host, width=1,height=1,bg=BG,highlightthickness=0,cursor="hand2")
        canvas.pack(fill="both", expand=True)
        canvas.bind("<Double-Button-1>",lambda e:self.shrink() if large else self.expand())
        return canvas

    def toggle(self):
        if not self.visible and not (self.app.session and self.app.session.ready):
            self.app.write("Сначала нажмите «Старт». Просмотр сам игру не запускает.")
            return
        self.visible=not self.visible
        self.toggle_btn.configure(text="Скрыть игру" if self.visible else "Показать игру")
        self.next_at=0
        if not self.visible:
            self.message(self.small,"Игра скрыта")
            self.note.set("Фоновый режим")

    def expand(self):
        if not self.visible:
            self.toggle()
            if not self.visible:
                return
        if self.popup:
            self.popup.lift()
            return
        self.popup = tk.Toplevel(self.app)
        self.popup.title("Roblox • Nectar Macro")
        self.popup.geometry("1050x750")
        self.large = self.build(self.popup,True)
        self.popup.protocol("WM_DELETE_WINDOW",self.shrink)
        self.popup.bind("<Escape>",lambda e:self.shrink())
        self.popup.attributes("-fullscreen",True)
        self.popup.focus_set()
        self.next_at=0

    def shrink(self):
        if self.popup:
            self.popup.destroy()
            self.popup=None
            self.next_at=0

    def fetch(self, session, canvas, size):
        try:
            data, note = sample(session,size)
        except Exception as exc:
            data, note = None, str(exc)[:120]
        self.results.put((session,canvas,data,note))

    def message(self,canvas,text):
        canvas.delete("all")
        self.photo=None
        canvas.create_text(canvas.winfo_width()//2,canvas.winfo_height()//2,
                           text=text,justify="center",fill=SOFT,font="Sans 12",width=410)

    def tick(self):
        if self.app.closing:
            return
        canvas=self.large if self.popup else self.small
        session=self.app.session
        now=time.monotonic()
        if self.canvas is not canvas:
            self.canvas=canvas
            self.next_at=0
        try:
            source,dest,data,note=self.results.get_nowait()
        except queue.Empty:
            pass
        else:
            self.inflight=False
            if self.visible and dest is canvas and source is session and canvas.winfo_viewable():
                if data:
                    self.photo=tk.PhotoImage(master=canvas,data=data,format="PPM")
                    canvas.delete("all")
                    canvas.create_image(canvas.winfo_width()//2,canvas.winfo_height()//2,image=self.photo)
                    self.note.set("●  Игра   "+note)
                    if self.first:
                        print("Nectar Macro preview connected",note,flush=True)
                        self.first=False
                else:
                    self.message(canvas,note)
                    self.note.set("Нет сигнала")
                    self.next_at=now+1
        if canvas.winfo_viewable() and not self.inflight and now>=self.next_at:
            if not session or not session.ready:
                self.note.set("Ожидание игры")
                self.message(canvas,"Нажмите «Старт»\nИгра запустится в фоне")
                self.next_at=now+.45
            elif not self.visible:
                self.note.set("Фоновый режим")
                self.message(canvas,"Игра скрыта")
                self.next_at=now+.5
            else:
                self.inflight=True
                self.next_at=now+(self.app.preview_delay if self.app.busy else .20)
                size=(canvas.winfo_width(),canvas.winfo_height())
                threading.Thread(target=self.fetch,args=(session,canvas,size),daemon=True).start()
        self.app.after(40,self.tick)
