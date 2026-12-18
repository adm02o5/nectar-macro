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
