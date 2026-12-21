"""Offline preview regressions. Set NECTAR_TEST_XVFB=1 only inside xvfb-run."""
import os
import queue
import time
import unittest
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import Mock, patch

import live


def make_view():
    v = live.Live.__new__(live.Live)
    v.app = SimpleNamespace(session=None, closing=False, after=Mock(), busy=False)
    v.small = Mock()
    v.small.winfo_viewable.return_value = True
    v.small.winfo_width.return_value, v.small.winfo_height.return_value = 800, 510
    v.small.bbox.return_value = (10, 40, 200, 60)
    v.canvas = v.popup = v.observer = v.empty_card = v.photo = None
    v.full_after_probe = v.probing = v.visible = v.inflight = False
    v.next_at, v.first, v.hint = 0, True, ""
    v.note, v.toggle_btn = Mock(), Mock()
    v.results, v.probes = queue.Queue(1), queue.SimpleQueue()
    return v


class PreviewTest(unittest.TestCase):
    def test_attach_only_borrows_capture_data(self):
        borrowed = Mock(env={"WAYLAND_DISPLAY":"wayland-8"})
        with patch("live.existing_session", return_value=borrowed):
            src = live.find_preview_source()
        self.assertIs(src.address, borrowed.address)
        self.assertEqual(src.env, borrowed.env)
        self.assertIsNot(src.env, borrowed.env)
        self.assertFalse(hasattr(src, "shutdown"))
        borrowed.close.assert_called_once_with()
        borrowed.shutdown.assert_not_called()

    def test_late_game_does_not_replace_app_session(self):
        v = make_view()
        ext = Mock(ready=True)
        with patch("live.threading.Thread") as thread:
            v.toggle()
            v.toggle()
            thread.assert_called_once()
            self.assertTrue(v.probing)
            v.probes.put((ext, ""))
            v.accept_probe()
        self.assertTrue(v.visible)
        self.assertIs(v.source(), ext)
        self.assertIsNone(v.app.session)
        v.toggle()
        self.assertFalse(v.visible)
        self.assertIsNone(v.source())
        ext.shutdown.assert_not_called()

    def test_new_local_session_beats_outstanding_probe(self):
        v = make_view()
        owned = Mock(ready=True)
        v.app.session = owned
        v.probes.put((Mock(ready=True), ""))
        v.accept_probe()
        self.assertIs(v.source(), owned)
        self.assertIsNone(v.observer)

    def test_no_game_is_retryable_without_start(self):
        v = make_view()
        v.probes.put((None, ""))
        with patch("live.threading.Thread") as t:
            v.accept_probe()
            self.assertFalse(v.visible)
            self.assertFalse(v.probing)
            self.assertTrue(v.hint)
            t.assert_not_called()
            v.toggle()
            t.assert_called_once()

    def test_hidden_and_unmapped_do_not_capture_or_repaint(self):
        v = make_view()
        with patch("live.threading.Thread") as thread:
            for _ in range(20):
                v.tick()
            v.small.delete.assert_called_once_with("all")
            self.assertEqual(v.small.create_text.call_count, 2)
            self.assertEqual(v.app.after.call_args.args[0], 250)
            v.visible, v.app.session = True, Mock(ready=True)
            v.small.winfo_viewable.return_value = False
            v.tick()
            thread.assert_not_called()

    def test_lost_external_source_can_be_retried(self):
        v = make_view()
        v.observer = Mock(ready=True)
        v.observer.address.is_socket.return_value = False
        v.inflight = v.visible = True
        v.results.put((v.observer, v.small, None, "Нет дисплея"))
        with patch("live.threading.Thread") as t:
            v.tick()
            self.assertFalse(v.visible)
            self.assertIsNone(v.observer)
            self.assertTrue(v.hint)
            t.assert_not_called()


@unittest.skipUnless(os.environ.get("NECTAR_TEST_XVFB")=="1", "run only in isolated Xvfb")
class PanelSmoke(unittest.TestCase):
    def test_actual_panel_buttons_and_synthetic_preview(self):
        import app
        def wait_until(check):
            end = time.monotonic()+3
            while time.monotonic()<end:
                panel.update()
                if check():
                    return
                time.sleep(.01)
            self.fail("Tk state did not update")
        pixels = b"P6\n1 1\n255\n"+bytes((255,190,10))
        with ExitStack() as scope:
            # No real sessions, startup benchmark, first-run overlay or input.
            scope.enter_context(patch("app.existing_session",return_value=None))
            scope.enter_context(patch.object(app.App,"measure"))
            scope.enter_context(patch("app.Tour"))
            start = scope.enter_context(patch.object(app.App,"start"))
            discover = scope.enter_context(patch("live.existing_session",return_value=None))
            fake = Mock(env={"WAYLAND_DISPLAY":"wayland-99"})
            sample = scope.enter_context(patch("live.sample",return_value=(pixels,"1 × 1")))
            panel = app.App()
            scope.callback(panel.destroy)
            panel.view_btn.invoke()
            wait_until(lambda: panel.live.small.winfo_viewable())
            panel.live.toggle_btn.invoke()  # nothing running yet
            wait_until(lambda: bool(panel.live.hint))
            self.assertFalse(panel.live.visible)
            discover.return_value = fake
            panel.live.toggle_btn.invoke()
            wait_until(lambda: panel.live.note.get().startswith("Прямой эфир"))
            self.assertIsNone(panel.session)
            self.assertEqual(len(panel.live.small.find_withtag("frame")), 1)
            panel.live.expand()
            wait_until(lambda: panel.live.large.winfo_viewable())
            self.assertTrue(panel.live.popup)
            panel.live.shrink()
            panel.live.toggle_btn.invoke()
            wait_until(lambda: panel.live.note.get()=="Кадры не снимаются")
            self.assertEqual(panel.live.small.find_withtag("frame"), ())
            self.assertGreater(sample.call_count, 0)
            fake.close.assert_called_once()
            fake.shutdown.assert_not_called()
            start.assert_not_called()
