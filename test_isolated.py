import unittest
from unittest.mock import patch, Mock
from isolated import Remote, Session, api, gui, c
from movement import k


class WindowsTests(unittest.TestCase):
    def test_api(self):
        for f in (api.GetMonitorInfo,api.MonitorFromWindow,api.GetAsyncKeyState,
                  api.SetCursorPos,api.keybd_event,api.mouse_event,
                  gui.GetWindowLong,gui.GetWindowRect,gui.SetWindowPos,
                  gui.ClientToScreen,gui.WindowFromPoint,gui.IsIconic):
            self.assertTrue(callable(f))

    def test_input(self):
        r=Remote.__new__(Remote)
        r.session=Mock()
        r.session.background=False
        with patch.object(api,"keybd_event") as key:
            r.session.focused.return_value=True
            r.write(1,k.KEY_W,1)
            r.session.focused.return_value=False
            with self.assertRaises(RuntimeError):
                r.write(1,k.KEY_A,1)
            r.write(1,k.KEY_W,0)
            self.assertEqual(key.call_count,2)
            self.assertEqual(key.call_args.args[2],c.KEYEVENTF_KEYUP)

    def test_paused_startup_explains_focus_without_input_then_stops(self):
        import threading
        import startup

        r=Remote.__new__(Remote)
        r.session=Mock(background=False)
        r.active=threading.Event()
        r.done=False
        r.lock=threading.RLock()
        r.down=set()
        r.keys=r.mouse=r
        pause_seen=threading.Event()
        messages=[]
        def report(message):
            messages.append(message)
            if "F1" in message and "F3" in message:
                pause_seen.set()
        r.report=report
        capture=Mock()
        def run():
            try:
                startup.claim(r,{"hive":2,"speed":28},capture,report)
            except SystemExit:
                pass
        t=threading.Thread(target=run, daemon=True)
        with patch.object(r,"write") as send:
            t.start()
            try:
                self.assertTrue(pause_seen.wait(2), messages)
                self.assertIn("окно Roblox активным", messages[-1])
                capture.assert_not_called()
                send.assert_not_called()
            finally:
                r.stop()
                t.join(2)
            self.assertFalse(t.is_alive())
            send.assert_not_called()
