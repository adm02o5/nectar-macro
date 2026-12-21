"""Offline lifecycle tests. No desktop, keyboard, game client or network is used."""
import json
import os
import select
import subprocess
import sys
import threading
import time
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import cv2
import numpy as np
import main
import plans
from app import App
from isolated import Session


def session():
    s = Session.__new__(Session)
    s.jobs, s.ready, s.env = [], True, {"WAYLAND_DISPLAY": "test"}
    s.address = Path("unopened-test-socket")
    s.tmp, s.log = Mock(), Mock()
    return s


def stubborn():
    child = Mock(pid=42)
    child.poll.return_value = None
    child.wait.side_effect = subprocess.TimeoutExpired("dummy", 2)
    return child


class LifecycleTest(unittest.TestCase):
    def test_panel_reopens_hidden_viewer(self):
        s = session()
        panel = SimpleNamespace(session=s, shutdown_pending=False, write=Mock())
        # The native camera and fallback viewer are never actually started.
        with patch("isolated.Path.is_file", return_value=False), patch("isolated.subprocess.Popen") as spawn:
            spawn.side_effect = [Mock(), Mock()]
            App.desktop(panel)
            first = s.viewer
            first.poll.return_value = None
            App.desktop(panel)
            self.assertIsNone(s.viewer)
            first.terminate.assert_called_once()
            first.wait.assert_called_once_with(timeout=.25)
            App.desktop(panel)
            self.assertIsNot(first, s.viewer)
            self.assertEqual(s.jobs, [])
            self.assertEqual(spawn.call_count, 2)

    def test_stuck_helpers_do_not_block_other_cleanup_or_prevent_retry(self):
        s = session()
        ok, stuck, viewer = Mock(), stubborn(), stubborn()
        ok.poll.return_value = None
        s.jobs = [ok, stuck]
        s.viewer = viewer
        with self.assertRaises(RuntimeError):
            s.shutdown()
        self.assertFalse(s.ready)
        ok.terminate.assert_called_once()
        for child, timeout in [(stuck, 2), (viewer, .25)]:
            child.kill.assert_called_once()
            self.assertEqual([c.kwargs for c in child.wait.call_args_list],
                             [{"timeout": timeout}] * 2)
        self.assertEqual(s.jobs, [stuck])
        self.assertIs(s.viewer, viewer)
        s.tmp.cleanup.assert_called_once()
        s.log.close.assert_called_once()
        stuck.poll.return_value = viewer.poll.return_value = -9
        s.shutdown()
        self.assertEqual(s.jobs, [])
        self.assertIsNone(s.viewer)

    @unittest.skipUnless(os.name == "posix", "uses Unix signals")
    def test_stop_reaps_real_child_ignoring_term(self):
        cmd = [sys.executable, "-B", "-c",
               "import signal,time; signal.signal(signal.SIGTERM,signal.SIG_IGN); "
               "print('ready',flush=True); time.sleep(5)"]
        with subprocess.Popen(cmd, stdout=subprocess.PIPE) as child:
            try:
                self.assertTrue(select.select([child.stdout], [], [], 3)[0])
                self.assertEqual(child.stdout.readline(), b"ready\n")
                Session.stop_process(child, timeout=.25)
                self.assertEqual(child.poll(), -9)
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait(timeout=1)


def config():
    cfg = json.loads((main.ROOT / "config.default.json").read_text())
    cfg.update(plan=plans.defaults(cfg), quest_mode=False)
    return cfg


class OfflineRunTest(unittest.TestCase):
    def test_persistent_capture_timeout_stops_after_five_attempts(self):
        io = Mock()
        with patch("main.Schedule"), patch("main.vision.capture", side_effect=
                subprocess.TimeoutExpired("grim", 3)) as capture:
            with self.assertRaises(subprocess.TimeoutExpired):
                main.run(io, config(), None, lambda _: None)
        self.assertEqual(capture.call_count, 5)
        self.assertEqual([c.args for c in io.hold.call_args_list], [("", .2)] * 4)

    def test_stop_cancels_during_capture_retry(self):
        io = Mock()
        io.hold.side_effect = SystemExit
        with patch("main.Schedule"), patch("main.vision.capture", side_effect=
                subprocess.TimeoutExpired("grim", 3)) as capture:
            with self.assertRaises(SystemExit):
                main.run(io, config(), None, lambda _: None)
        self.assertEqual(capture.call_count, 1)
        io.hold.assert_called_once_with("", .2)

    def test_main_run_offline_soak(self):
        # For a timed run: NECTAR_SOAK_SECONDS=60 python -B -m unittest
        # test_offline_stability.OfflineRunTest.test_main_run_offline_soak
        seconds = min(300., max(0., float(os.environ.get("NECTAR_SOAK_SECONDS", "0"))))
        cfg = config()
        hive = np.full((1040, 1280, 3), 60, np.uint8)
        h, w = main.vision.HUD.shape[:2]
        hive[19:19+h, 630:630+w] = cv2.cvtColor(main.vision.HUD, cv2.COLOR_GRAY2BGR)
        field = hive.copy()
        shot = hive
        captures = cycles = failures = 0
        stopped = False
        def capture(*args):
            nonlocal captures, failures
            captures += 1
            if captures % 17 == 0:
                failures += 1
                raise subprocess.TimeoutExpired("synthetic-grim", 3)
            return shot
        def depart(*args):
            nonlocal shot
            shot = field
        def convert(*args):
            nonlocal shot
            shot = hive
        def report(msg):
            nonlocal cycles, stopped, next_update
            if msg.startswith("Цикл "):
                cycles += 1
                now = time.monotonic()
                if seconds and now >= next_update and now < end:
                    print(f"offline: {now-start:.0f}s, {cycles} cycles, {failures} timeouts recovered", flush=True)
                    next_update = now + 10
                if cycles >= 64 and now >= end:
                    stopped = True
                elif seconds:
                    time.sleep(.002)  # Avoid saturating a CPU on extended runs.
        def wait():
            if stopped:
                raise SystemExit
        noop = lambda *args, **kw: None
        io = SimpleNamespace(wait=wait, hold=noop)
        fake = {"vision.capture": capture, "pine.empty": lambda f: f is hive,
                "pine.at_hive": lambda *a: True, "route": noop, "navigation.depart": depart,
                "navigation.pickup": lambda *a: True, "gather": lambda *a: "Порог заполнения",
                "convert": convert, "Schedule": lambda p: SimpleNamespace(scan=lambda *a: [])}
        with ExitStack() as stack:
            for name, replacement in fake.items():
                stack.enter_context(patch("main."+name, replacement))
            threads = threading.active_count()
            fd_path = Path("/proc/self/fd")
            fds = len(os.listdir(fd_path)) if fd_path.is_dir() else None
            start = time.monotonic()
            end = start + seconds
            next_update = start + 10
            with self.assertRaises(SystemExit):
                main.run(io, cfg, None, report)
            self.assertEqual(threading.active_count(), threads)
            if fds is not None:
                self.assertEqual(len(os.listdir(fd_path)), fds)
        self.assertGreaterEqual(cycles, 64)
        self.assertGreater(failures, 0)
        if seconds:
            print(f"offline soak: {time.monotonic()-start:.1f}s; {cycles} simulated cycles; "
                  f"{failures} timeouts recovered; {captures} captures; fds={fds}; threads={threads}")
