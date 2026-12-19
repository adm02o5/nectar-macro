"""Foreground and optional window-only Roblox session on Windows."""
import background
import os
import ctypes
import time
import threading
import psutil
import win32api as api
import win32gui as gui
import win32con as c
import win32process
import mss
import numpy as np
import cv2
from movement import Controls, k
from updater import DATA


def existing_session():
    return None


def player(hwnd):
    try:
        pid = win32process.GetWindowThreadProcessId(hwnd)[1]
        return psutil.Process(pid).name().lower() == "robloxplayerbeta.exe"
    except (psutil.Error, OSError, gui.error):
        return False


class Session:
    background = False
    ready = False
    attached = True
    address = DATA / "session"
    hwnd = None

    @property
    def env(self):
        return self

    def start(self, cancel):
        os.startfile("roblox://experiences/start?placeId=1537690962")
        for _ in range(900):
            if cancel.wait(.1) or api.GetAsyncKeyState(c.VK_F3) & 32768:
                raise RuntimeError("Запуск остановлен")
            h = gui.GetForegroundWindow()
            if h and player(h) and gui.GetWindowText(h).lower().startswith("roblox"):
                self.hwnd = h
                # Resize only a normal, decorated window. Leave fullscreen alone.
                if (gui.GetWindowLong(h,c.GWL_STYLE) & c.WS_CAPTION and
                        not ctypes.windll.user32.IsZoomed(h)):
                    monitor = api.MonitorFromWindow(h, 2)
                    x,y,r,b = api.GetMonitorInfo(monitor)["Work"]
                    l,t,right,bottom = gui.GetWindowRect(h)
                    _,_,w,height = gui.GetClientRect(h)
                    dx,dy = right-l-w,bottom-t-height
                    scale = min(1,(r-x-dx)/1280,(b-y-dy)/1040)
                    width = round(1280*scale)+dx
                    height = round(1040*scale)+dy
                    gui.SetWindowPos(h,0,(x+r-width)//2,(y+b-height)//2,width,height,
                                     c.SWP_NOZORDER | c.SWP_NOACTIVATE | 0x4000)
                self.ready = True
                return
        raise RuntimeError("Откройте Roblox Player и оставьте его активным")

    def focused(self):
        return self.ready and gui.GetForegroundWindow() == self.hwnd and not gui.IsIconic(self.hwnd)

    def rect(self):
        if not self.focused() or not player(self.hwnd):
            raise RuntimeError("Вернитесь в Roblox и нажмите F1")
        x, y = gui.ClientToScreen(self.hwnd, (0,0))
        _, _, w, h = gui.GetClientRect(self.hwnd)
        if w < 640 or h < 480:
            raise RuntimeError("Разверните окно Roblox")
        return x, y, w, h

    def target(self):
        if not self.ready or not self.hwnd or not player(self.hwnd):
            raise RuntimeError("Окно Roblox закрыто")
        return self.hwnd

    def send_behind(self):
        if not self.background:
            return False
        hwnd=self.target()
        if gui.IsIconic(hwnd):
            raise RuntimeError("Разверните Roblox из панели задач")
        try:
            gui.SetWindowPos(hwnd,c.HWND_BOTTOM,0,0,0,0,
                             c.SWP_NOMOVE | c.SWP_NOSIZE | c.SWP_NOACTIVATE)
        except gui.error:
            return False
        return True

    def capture(self):
        if self.background:
            return background.capture(self.target())
        x,y,w,h = self.rect()
        with mss.mss() as screen:
            frame = np.array(screen.grab((x,y,x+w,y+h)))[:,:,:3]
        if not self.focused():
            raise RuntimeError("Окно игры потеряло фокус")
        return cv2.resize(frame, (1280,1040))

    def close(self):
        self.ready = False


class Remote(Controls):
    def __init__(self, path, stack, session):
        self.session = session
        self.done = False
        self.down = set()
        self.lock = threading.RLock()
        self.active = threading.Event()
        self.keys = self.mouse = self
        self.worker = threading.Thread(target=self.listen, daemon=True)
        self.worker.start()
        stack.callback(self.close)

    def listen(self):
        try:
            while not self.done:
                if api.GetAsyncKeyState(c.VK_F3) & 32768:
                    break
                if not self.session.hwnd or not gui.IsWindow(self.session.hwnd):
                    self.session.close()
                    break
                if (gui.IsIconic(self.session.hwnd) or (not self.session.background and not self.session.focused())) or api.GetAsyncKeyState(c.VK_F2) & 32768:
                    self.pause()
                elif api.GetAsyncKeyState(c.VK_F1) & 32768:
                    self.active.set()
                time.sleep(.025)
        finally:
            self.stop()

    def write(self, kind, code, state):
        if self.session.background:
            if not state and not player(self.session.hwnd):
                return
            return background.send(self.session.target(),code,state)
        if state and not self.session.focused():
            raise RuntimeError("Фокус потерян • ввод остановлен")
        if code == k.BTN_LEFT:
            api.mouse_event(c.MOUSEEVENTF_LEFTDOWN if state else c.MOUSEEVENTF_LEFTUP,0,0,0,0)
        else:
            api.keybd_event(code, ctypes.windll.user32.MapVirtualKeyW(code,0), 0 if state else c.KEYEVENTF_KEYUP, 0)

    def syn(self):
        pass

    def pointer(self,x,y,mask):
        self.wait()
        with self.lock:
            if self.done or not self.active.is_set():
                return
            if self.session.background:
                return background.mouse(self.session.target(),x,y,mask)
            left,top,w,h = self.session.rect()
            pos = left+int(x*w/1280), top+int(y*h/1040)
            if ctypes.windll.user32.GetAncestor(gui.WindowFromPoint(pos),2) != self.session.hwnd:
                raise RuntimeError("Окно игры перекрыто")
            api.SetCursorPos(pos)
            if mask == 1:
                self.write(1,k.BTN_LEFT,1)
                self.write(1,k.BTN_LEFT,0)
            elif mask in (8,16) and self.session.focused():
                api.mouse_event(c.MOUSEEVENTF_WHEEL,0,0,120 if mask==8 else -120,0)
