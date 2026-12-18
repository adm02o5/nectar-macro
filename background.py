"""Window-only I/O. Never fall back to desktop capture or global events."""
import ctypes
from ctypes import wintypes
import cv2
import numpy as np
import win32api
import win32con as c
import win32gui as gui
import win32ui

from movement import k

print_window = ctypes.windll.user32.PrintWindow
print_window.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
print_window.restype = wintypes.BOOL


def capture(hwnd):
    _, _, w, h = gui.GetClientRect(hwnd)
    if w < 640 or h < 480 or gui.IsIconic(hwnd):
        raise RuntimeError("Разверните Roblox из панели задач")
    raw = gui.GetDC(hwnd)
    try:
        dc = win32ui.CreateDCFromHandle(raw)
        mem = dc.CreateCompatibleDC()
        try:
            bmp = win32ui.CreateBitmap()
            bmp.CreateCompatibleBitmap(dc,w,h)
            old = mem.SelectObject(bmp)
            try:
                if not print_window(hwnd, mem.GetSafeHdc(), 3):
                    raise RuntimeError("Не удалось получить кадр Roblox")
                pixels = bmp.GetBitmapBits(True)
            finally:
                mem.SelectObject(old)
                gui.DeleteObject(bmp.GetHandle())
        finally:
            mem.DeleteDC()
            if hasattr(dc,"Detach"):
                dc.Detach()
    finally:
        gui.ReleaseDC(hwnd,raw)
    frame = np.frombuffer(pixels,np.uint8).reshape(h,w,4)[:,:,:3]
    if frame[::8,::8].std() < 3:
        raise RuntimeError("Нет изображения в фоне. Отключите фоновый режим.")
    return cv2.resize(frame,(1280,1040))


def pack(x,y):
    return (x & 65535) | ((y & 65535)<<16)


def mouse(hwnd,x,y,mask):
    _,_,w,h = gui.GetClientRect(hwnd)
    point = int(x*w/1280),int(y*h/1040)
    pos = pack(*point)
    gui.PostMessage(hwnd,c.WM_MOUSEMOVE,0,pos)
    if mask in (8,16):
        gui.PostMessage(hwnd,c.WM_MOUSEWHEEL,pack(0,120 if mask==8 else -120),
                        pack(*gui.ClientToScreen(hwnd,point)))
    elif mask == 1:
        gui.PostMessage(hwnd,c.WM_LBUTTONDOWN,1,pos)
        gui.PostMessage(hwnd,c.WM_LBUTTONUP,0,pos)


def send(hwnd,code,down):
    if code == k.BTN_LEFT:
        _,_,w,h = gui.GetClientRect(hwnd)
        gui.PostMessage(hwnd,c.WM_LBUTTONDOWN if down else c.WM_LBUTTONUP,
                        int(down),pack(w//2,h//2))
    else:
        bits = 1 | (ctypes.windll.user32.MapVirtualKeyW(code,0)<<16)
        gui.PostMessage(hwnd,c.WM_KEYDOWN if down else c.WM_KEYUP,code,
                        bits if down else bits | 0xC0000000)
