"""Запись только игровых команд из активного окна с предпросмотром."""
import queue
import socket
import struct
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox
import cv2
import vision
from isolated import connect

KEYS = {c:c.upper() for c in "wasde1234567"}
KEYS["space"]="SPACE"


class Trace:
    def __init__(self):
        self.down=set()
        self.start=None
        self.steps=[]

    def change(self,key,pressed,now):
        if (key in self.down)==pressed:
            return False
        if self.start is not None:
            duration=round(now-self.start,3)
            if duration>0:
                combo="+".join(sorted(self.down))
                while duration>0:
                    self.steps.append(f"@{combo} {min(duration,120)}")
                    duration=round(duration-120,3)
        self.start=now
        if pressed:
            self.down.add(key)
        else:
            self.down.remove(key)
        return True


def record(app,target):
    if app.busy or not app.session or not app.session.ready:
        return messagebox.showinfo("Запись","Откройте Sober и остановите макрос.")
    sock=socket.socket(socket.AF_UNIX)
    sock.settimeout(3)
    try:
        sock.connect(str(app.session.address))
        connect(sock)
    except Exception as exc:
        sock.close()
        return messagebox.showerror("Нет подключения",str(exc))
    win=tk.Toplevel(app,bg="#12171f")
    win.title("Запись пути • английская раскладка")
    trace=Trace()
    done=threading.Event()
    frames=queue.Queue(1)
    screen=tk.Label(win,bg="#12171f")
    screen.pack()
    status=tk.StringVar(value="Начните движение • WASD, E, пробел, 1–7")
    tk.Label(win,textvariable=status,bg="#12171f",fg="#ffcb59").pack(pady=5)
    buttons=ttk.Frame(win)
    buttons.pack()
    pending={}

    def preview():
        while not done.is_set():
            if not frames.full():
                try:
                    shot=vision.capture("",app.session.env)
                    small=cv2.resize(shot,(704,572),interpolation=cv2.INTER_AREA)
                    frames.put(cv2.imencode(".ppm",small)[1].tobytes())
                except Exception as exc:
                    frames.put(exc)
                    return
            done.wait(.065)

    def send(key,state):
        if trace.change(key,state,time.monotonic()):
            sym=32 if key=="SPACE" else ord(key.lower())
            sock.sendall(struct.pack(">BBxxI",4,int(state),sym))
            status.set(f"Шагов {len(trace.steps)}   •   {' + '.join(sorted(trace.down)) or 'Пауза'}   •   F3 завершить")

    def finish(apply=False):
        if done.is_set():
            return
        done.set()
        for job in pending.values():
            win.after_cancel(job)
        try:
            for key in list(trace.down):
                send(key,False)
        except OSError:
            apply=False
        finally:
            sock.close()
            win.destroy()
        if apply and trace.steps:
            if not target.get().strip() or messagebox.askyesno("Маршрут","Заменить текущий путь записью?"):
                target.set("\n".join(trace.steps))
                app.write("Путь записан. Проверьте команды и нажмите «Сохранить».")

    def update():
        if done.is_set():
            return
        if not frames.empty():
            data=frames.get()
            if isinstance(data,Exception):
                finish()
                return messagebox.showerror("Захват",str(data))
            screen.image=tk.PhotoImage(data=data,format="PPM")
            screen.configure(image=screen.image)
        win.after(40,update)

    def transition(key,state):
        pending.pop(key,None)
        try:
            send(key,state)
        except OSError:
            finish()
            messagebox.showerror("Запись","Потеряно подключение к игре")

    def event(e):
        key=KEYS.get(e.keysym.lower())
        if not key:
            return
        if key in pending:
            win.after_cancel(pending.pop(key))
        if e.type==tk.EventType.KeyPress:
            transition(key,True)
        else:
            pending[key]=win.after(12,lambda:transition(key,False))
        return "break"

    ttk.Button(buttons,text="Применить путь • F3",command=lambda:finish(True)).pack(side="left")
    ttk.Button(buttons,text="Отмена",command=finish).pack(side="left")
    win.bind("<KeyPress>",event)
    win.bind("<KeyRelease>",event)
    win.bind("<F3>",lambda e:finish(True))
    win.bind("<Escape>",lambda e:finish())
    win.bind("<FocusOut>",lambda e:win.after_idle(lambda:finish(True) if not done.is_set() and win.focus_displayof() is None else None))
    win.protocol("WM_DELETE_WINDOW",finish)
    win.transient(app)
    win.grab_set()
    win.focus_set()
    threading.Thread(target=preview,daemon=True).start()
    update()
    win.wait_window()
