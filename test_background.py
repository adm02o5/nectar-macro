import unittest
from unittest.mock import patch
from isolated import Session, gui


class Focus(unittest.TestCase):
    def test_unfocused(self):
        s=Session()
        s.hwnd=10
        s.ready=True
        with patch.object(gui,"GetForegroundWindow",return_value=11):
            self.assertFalse(s.focused())
            with self.assertRaises(RuntimeError):
                s.capture()

    def test_targeted(self):
        from isolated import Remote, api, c
        from movement import k
        from unittest.mock import Mock
        r = Remote.__new__(Remote)
        r.session = Mock(background=True)
        r.session.target.return_value = 55
        with patch.object(gui,"PostMessage") as post, patch.object(api,"keybd_event") as key, patch.object(api,"mouse_event") as mouse, patch.object(gui,"GetClientRect",return_value=(0,0,1280,1040)):
            r.write(1,k.KEY_W,1)
            r.write(1,k.BTN_LEFT,1)
            self.assertEqual([x.args[:2] for x in post.call_args_list],[(55,c.WM_KEYDOWN),(55,c.WM_LBUTTONDOWN)])
            key.assert_not_called()
            mouse.assert_not_called()

    def test_only_lower_background_player(self):
        from isolated import c
        s=Session()
        with patch.object(s,"target",return_value=42), patch.object(gui,"IsIconic",return_value=False), patch.object(gui,"SetWindowPos") as move:
            self.assertFalse(s.send_behind())
            move.assert_not_called()
            s.background=True
            self.assertTrue(s.send_behind())
            move.assert_called_once_with(42,c.HWND_BOTTOM,0,0,0,0,c.SWP_NOMOVE|c.SWP_NOSIZE|c.SWP_NOACTIVATE)

    def test_real_windows_visibility(self):
        import tkinter as tk
        import ctypes
        root=tk.Tk()
        self.addCleanup(root.destroy)
        root.geometry("800x600")
        root.update()
        s=Session()
        s.hwnd=ctypes.windll.user32.GetAncestor(root.winfo_id(),2)
        s.ready=s.background=True
        with patch("isolated.player",side_effect=lambda h:h==s.hwnd):
            try:
                s.hide()
                self.assertFalse(gui.IsWindowVisible(s.hwnd))
            finally:
                s.restore()
            self.assertTrue(gui.IsWindowVisible(s.hwnd))

    def test_frozen_frame(self):
        import numpy as np
        s=Session()
        frame=np.zeros((1040,1280,3),np.uint8)
        with patch("isolated.time.monotonic",side_effect=[1,4,11]):
            s.track(frame)
            s.track(frame+20)
            with self.assertRaises(RuntimeError):
                s.track(frame+20)

    def test_background_capture_timeout_is_single_flight(self):
        import threading
        from unittest.mock import Mock, sentinel

        # A non-minimized but backgrounded window may hang in PrintWindow too.
        # Neither mode may queue more threads or fall back to desktop capture.
        for hidden in (False, True):
            with self.subTest(hidden=hidden):
                s=Session()
                s.background=True
                s.hidden=hidden
                release=threading.Event()
                def blocked(hwnd):
                    release.wait(5)
                    return sentinel.expired
                with patch.object(s,"target",return_value=42), \
                     patch("isolated.WINDOW_CAPTURE_TIMEOUT",.05), \
                     patch("background.capture",Mock(side_effect=blocked)) as read, \
                     patch("isolated.mss.mss") as desktop, \
                     patch.object(gui,"IsWindowVisible",return_value=not hidden), \
                     patch.object(s,"track"):
                    try:
                        with self.assertRaisesRegex(RuntimeError,"Время захвата"):
                            s.capture()
                        with self.assertRaisesRegex(RuntimeError,"не отвечает"):
                            s.capture()
                        read.assert_called_once_with(42)
                        desktop.assert_not_called()
                    finally:
                        release.set()
                        if s.pending is not None:
                            s.pending.join(2)
                    # A late frame is stale; require a new read instead.
                    read.side_effect=None
                    read.return_value=sentinel.fresh
                    self.assertIs(s.capture(),sentinel.fresh)
                    desktop.assert_not_called()
