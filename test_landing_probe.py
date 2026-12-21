"""Offline landing-probe regressions; no VNC or gameplay."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import cv2
import numpy as np
import pine
from landing_probe import LandingProbe


class LandingProbeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runtime = Path(self.tmp.name).resolve()
        self.address = self.runtime / "bee-test" / "game.sock"
        self.address.parent.mkdir()
        self.address.touch()
        self.env = {"XDG_RUNTIME_DIR":str(self.runtime),"WAYLAND_DISPLAY":"wayland-9"}
        self.output = self.runtime / "landing-test"
        self.frame = np.zeros((1040,1280,3), np.uint8)

    def probe(self):
        with patch.dict(os.environ, {"XDG_RUNTIME_DIR":str(self.runtime),
                                     "WAYLAND_DISPLAY":"wayland-1"}), \
             patch.object(LandingProbe, "_identity", return_value=((1,10),(1,20))), \
             patch("isolated.linked_games", return_value={self.address:"7"}):
            probe=LandingProbe(SimpleNamespace(address=self.address,env=self.env),self.output)
        probe._identity = Mock(return_value=probe.inodes)
        return probe

    def test_grabs_require_same_private_source_and_do_not_open_output_when_invalid(self):
        probe = self.probe()
        self.assertFalse(probe.matches_env({**self.env, "WAYLAND_DISPLAY":"wayland-1"}))
        self.assertFalse(probe.matches_env({**self.env, "WAYLAND_SOCKET":"4"}))
        probe._identity.return_value=((1,11),(1,20))
        with patch("landing_probe.vision.capture") as capture:
            probe._sample("untrusted")
        capture.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_rejection_records_five_cropped_frames_but_keeps_guard_decision(self):
        probe = self.probe()
        with patch("landing_probe.vision.capture",return_value=self.frame) as capture, \
             patch("landing_probe.vision.check_game",side_effect=lambda frame:frame), \
             patch("landing_probe.threading.Timer") as timer, \
             patch("landing_probe.time.sleep"):
            probe.before_flight(5)
            probe._sample(timer.call_args.kwargs["args"][0])
            probe.landing(self.frame,("road",.91),False,False)
            probe.landing(self.frame,("pine",1.0),True,True)
        self.assertEqual(capture.call_count,4)
        capture.assert_called_with("",probe.env)
        self.assertEqual(len(list(self.output.glob("*.png"))),5)
        self.assertEqual(len(list(self.output.glob("*.json"))),5)
        self.assertEqual(self.output.stat().st_mode & 0o777,0o700)
        data=json.loads((self.output/"03-guard-frame.json").read_text())
        later=json.loads((self.output/"04-after-rejection.json").read_text())
        self.assertFalse(data["guard_accepted"])
        self.assertTrue(data["used_by_guard"])
        self.assertEqual((data["scene"],data["hive_slot"]),("road",5))
        self.assertFalse(later["used_by_guard"])
        self.assertEqual(cv2.imread(str(self.output/"03-guard-frame.png")).shape,(265,378,3))

    def test_default_route_still_rejects_without_probe_or_extra_frames(self):
        with patch("pine.cannon"), patch("pine.route"), \
             patch("pine.scene.predict",return_value=("road",.89)), \
             patch("pine.flowers",return_value=False), \
             patch("navigation.visible",return_value=False), \
             patch("landing_probe.vision.capture") as diagnostic_capture:
            frame=Mock(return_value=self.frame)
            with self.assertRaisesRegex(RuntimeError,"После посадки"):
                pine.to_field(Mock(),{"route":pine.RAMP+pine.FLIGHT},frame,Mock())
        frame.assert_called_once()
        diagnostic_capture.assert_not_called()
        self.assertFalse(self.output.exists())
