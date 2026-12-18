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
