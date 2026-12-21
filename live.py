"""Read-only live view. A single worker samples only the private display."""
import os
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk
from types import SimpleNamespace

import cv2
import vision

from isolated import existing_session
from theme import BG, PANEL, INK, SOFT, GOLD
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


def find_preview_source():
    """Borrow capture coordinates, never adopt ownership or a game controller."""
    borrowed = existing_session()
    if borrowed is None:
        return None
    try:
        return SimpleNamespace(address=borrowed.address, env=borrowed.env.copy(), ready=True)
    finally:
        borrowed.close()  # existing_session's wrapper; only releases its own resources.


class Live:
    def __init__(self, app, tabs):
        self.app = app
        self.popup = None
        self.canvas = None
        self.photo = None
        self.inflight = False
        self.first = True
        self.observer = None
        self.probing = False
        self.full_after_probe = False
        self.probes = queue.SimpleQueue()
        self.empty_card = None
        self.hint = ""
        self.visible = False
        self.results = queue.Queue(maxsize=1)
        self.next_at = 0
        self.note = tk.StringVar(value="Кадры не снимаются")
        self.page = tk.Frame(tabs, bg=PANEL)
        tabs.insert(0, self.page, text="Главная")
        self.small = self.build(self.page, False)
        self.timer = app.after(100,self.tick)

    def stop_polling(self):
        if self.timer is not None:
            self.app.after_cancel(self.timer)
            self.timer = None

    def build(self, host, large):
        app=self.app
        if large:
            side = tk.Frame(host, bg=PANEL, padx=16, pady=12)
            side.pack(side="right", fill="y")
            tk.Label(side, text="Nectar Macro", font="Inter 15 bold", bg=PANEL,
                     fg=INK).pack(anchor="w", pady=(0,12))
            if self.observer is None:
                tk.Label(side, textvariable=app.status, bg=PANEL, fg=GOLD).pack(anchor="w")
                tk.Label(side, textvariable=app.percent, bg=PANEL, fg=SOFT).pack(anchor="w")
                ttk.Button(side,text="Пауза  F2",command=app.pause).pack(fill="x",pady=(14,4))
                ttk.Button(side,text="Стоп  F3",command=app.stop).pack(fill="x")
            else:
                tk.Label(side,text="Только просмотр",bg=PANEL,fg=SOFT).pack(anchor="w")
            ttk.Button(side,text="Вернуться в панель  Esc",command=self.shrink).pack(fill="x",pady=12)
        foot=tk.Frame(host,bg=PANEL,padx=12,pady=8)
        foot.pack(side="bottom",fill="x")
        if not large:
            self.toggle_btn=ttk.Button(foot,text="Показать игру",command=self.toggle)
            self.toggle_btn.pack(side="right")
            ttk.Button(foot,text="На весь экран",command=self.expand).pack(side="right",padx=6)
        tk.Label(foot,text="Игра",bg=PANEL,fg=INK,font="Inter 10 bold").pack(side="left",padx=(0,10))
        tk.Label(foot,textvariable=self.note,bg=PANEL,fg=SOFT,font="Inter 9").pack(side="left")
        canvas = tk.Canvas(host, width=1,height=1,bg=BG,highlightthickness=0,cursor="hand2")
        canvas.pack(fill="both", expand=True)
        canvas.bind("<Double-Button-1>",lambda e:self.shrink() if large else self.expand())
        return canvas

    def source(self):
        owned = self.app.session
        return owned if owned is not None else self.observer

    def discover(self):
        try:
            self.probes.put((find_preview_source(), ""))
        except (OSError, ValueError, KeyError) as exc:
            self.probes.put((None, f"Не удалось найти игру: {exc}"))

    def show(self, fullscreen=False):
        if self.probing:
            self.full_after_probe |= fullscreen
            return
        session = self.source()
        if session is None:
            self.hint = ""
            self.probing = True
            self.full_after_probe = fullscreen
            self.toggle_btn.configure(text="Ищу игру…", state="disabled")
            threading.Thread(target=self.discover, daemon=True).start()
        elif session.ready:
            self.visible = True
            self.hint = ""
            self.toggle_btn.configure(text="Скрыть игру", state="normal")
            self.next_at = 0
            if fullscreen:
                self.open_fullscreen()
        else:
            self.hint = "Игра запускается. Попробуйте ещё раз через несколько секунд."

    def toggle(self):
        if not self.visible:
            return self.show()
        self.hide()

    def hide(self):
        self.visible = False
        self.observer = None
        self.hint = ""
        self.next_at = 0
        self.toggle_btn.configure(text="Показать игру", state="normal")

    def accept_probe(self):
        try:
            found, error = self.probes.get_nowait()
        except queue.Empty:
            return
        self.probing = False
        self.toggle_btn.configure(text="Показать игру", state="normal")
        if self.app.session is None:
            self.observer = found
        fullscreen, self.full_after_probe = self.full_after_probe, False
        if self.source() is None:
            self.hint = error or "Запустите игру из макроса и повторите поиск."
        else:
            self.show(fullscreen and self.small.winfo_viewable())

    def expand(self):
        if not self.visible:
            return self.show(fullscreen=True)
        self.open_fullscreen()

    def open_fullscreen(self):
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

    def status(self, text):
        if self.note.get() != text:
            self.note.set(text)

    def card(self, canvas, title, detail):
        w, h = canvas.winfo_width(), canvas.winfo_height()
        key = (canvas, w, h, title, detail)
        if key == self.empty_card:
            return
        self.empty_card = key
        self.photo = None
        canvas.delete("all")
        width = max(1, min(480, w-32))
        title_id = canvas.create_text(w//2,h//2-18,anchor="s",text=title,width=width,
                                      justify="center",fill=INK,font="Inter 16 bold")
        _, _, _, bottom = canvas.bbox(title_id)
        canvas.create_text(w//2,bottom+8,anchor="n",text=detail,width=width,
                           justify="center",fill=SOFT,font="Inter 10")

    def tick(self):
        self.timer = None
        if self.app.closing:
            return
        if self.probing:
            self.accept_probe()
        if self.app.session is not None:
            self.observer = None
        canvas = self.large if self.popup else self.small
        session = self.source()
        now = time.monotonic()
        mapped = bool(canvas.winfo_viewable())
        if self.canvas is not canvas:
            self.canvas = canvas
            self.next_at = 0
        try:
            source, dest, data, note = self.results.get_nowait()
        except queue.Empty:
            pass
        else:
            self.inflight = False
            if self.visible and dest is canvas and source is session and mapped:
                if data:
                    self.empty_card = None
                    self.photo = tk.PhotoImage(master=canvas, data=data, format="PPM")
                    if not canvas.find_withtag("frame"):
                        canvas.delete("all")
                        canvas.create_image(0,0,image=self.photo,tags="frame")
                    else:
                        canvas.itemconfigure("frame",image=self.photo)
                    canvas.coords("frame",canvas.winfo_width()//2,canvas.winfo_height()//2)
                    self.status("Прямой эфир  ·  "+note)
                    if self.first:
                        print("Nectar Macro preview connected",note,flush=True)
                        self.first = False
                elif session is self.observer and not session.address.is_socket():
                    self.shrink()
                    self.hide()
                    self.hint = "Сессия закрыта. Откройте игру и повторите поиск."
                else:
                    self.card(canvas,"Нет изображения",note)
                    self.status("Пробую снова")
                    self.next_at = now+1
        if self.visible and (session is None or not session.ready):
            self.shrink()
            self.hide()
            self.hint = "Сессия завершена. Можно подключиться к другой игре."
        if self.canvas is (self.large if self.popup else self.small) and mapped:
            if not self.visible:
                if self.probing:
                    self.status("Подключение")
                    self.card(canvas,"Ищу игру","Проверяю, есть ли уже запущенная сессия Nectar Macro.")
                elif self.hint:
                    self.status("Нет подключения")
                    self.card(canvas,"Игра недоступна",self.hint)
                else:
                    self.status("Кадры не снимаются")
                    self.card(canvas,"Просмотр игры выключен",
                              "Нажмите «Показать игру», чтобы видеть сбор. Просмотр не запускает игру.")
            elif not self.inflight and now >= self.next_at:
                self.inflight = True
                self.next_at = now+(self.app.preview_delay if self.app.busy else .20)
                size = canvas.winfo_width(), canvas.winfo_height()
                threading.Thread(target=self.fetch,args=(session,canvas,size),daemon=True).start()
        self.timer = self.app.after(50 if self.probing or (self.visible and mapped) else 250,self.tick)
