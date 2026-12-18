from unittest import TestCase
from unittest.mock import Mock, patch
from isolated import Session


class BackgroundTest(TestCase):
    def test_launch_without_window(self):
        session=Session.__new__(Session)
        session.env={}
        session.launch=Mock()
        session.view=Mock()
        session.launch_game()
        session.view.assert_not_called()
        self.assertIn("org.vinegarhq.Sober", session.launch.call_args.args[0])
        self.assertTrue(session.ready)
