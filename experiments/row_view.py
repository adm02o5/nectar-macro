"""Visible, read-only monitor of just the test-owned game. Never forwards input."""
import os
import sys
import subprocess
from pathlib import Path
import time

def show(session):
    display=session.env["WAYLAND_DISPLAY"]
    if display==os.environ.get("WAYLAND_DISPLAY","wayland-0") or not session.address.is_socket():
        raise RuntimeError("Private session required")
    marker=session.dir/"preview-ready"
    proc=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),display,str(session.address)])
    session.viewer=proc
    for _ in range(70):
        if proc.poll() is not None:
            break
        if marker.is_file():
            return
        time.sleep(.1)
    raise RuntimeError("Preview not visible")

def preview(display,address):
    import tkinter as tk
    from types import SimpleNamespace
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from live import sample
    win=tk.Tk()
    win.title("Nectar Macro  •  Проверка маршрута  |  Только просмотр")
    view=tk.Label(win,bg="#181a1d",bd=0)
    view.pack()
    sock=Path(address)
    own=sock.stat().st_ino
    src=SimpleNamespace(address=sock,env=dict(os.environ,WAYLAND_DISPLAY=display))
    def tick():
        if not sock.is_socket() or sock.stat().st_ino!=own:
            win.destroy()
            return
        try:
            data,_=sample(src,(640,520))
            view.image=tk.PhotoImage(data=data,format="PPM")
            view.config(image=view.image)
            if win.winfo_ismapped() and not sock.with_name("preview-ready").exists():
                sock.with_name("preview-ready").touch()
        except Exception as e:
            view.config(text=str(e))
        win.after(350,tick)
    win.after(20,tick)
    win.mainloop()

if __name__=="__main__":
    preview(*sys.argv[1:])
