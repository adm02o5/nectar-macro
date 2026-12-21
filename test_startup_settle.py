"""Post-calibration startup failure replay using real pad geometry."""
import unittest
from unittest.mock import Mock, call, patch

import numpy as np
import startup


def row(shift=0, dy=0):
    image = np.zeros((1040,1280,3),np.uint8)
    for x in (165,400,640,875,1105):
        image[382+dy:410+dy,x+shift-60:x+shift+60]=255
    return image


class StartupSettleReplay(unittest.TestCase):
    def run_replay(self, recover):
        io=Mock(x=640,y=520)
        cfg={"hive":4,"speed":28,"auto_speed":True}
        normal, shifted, missed = row(), row(-68), row(dy=47)
        claim, owned = object(), object()
        initial=[normal]*4+[shifted,normal,missed]
        tail=[normal,normal,claim,claim,owned] if recover else [missed]*3
        data=iter(initial+tail)
        snapshots=[]
        def capture():
            snapshots.append(list(io.hold.call_args_list))
            return next(data)
        with patch("startup.vision.check_game",side_effect=lambda f:f), \
             patch("startup.pine.hint",side_effect=lambda f,n:
                   f is claim and n=="claim" or f is owned and n=="idle"):
            if recover:
                self.assertEqual(startup.claim(io,cfg,capture,Mock()),4)
                io.hold.assert_any_call("E",.12)
                self.assertEqual(snapshots[7][len(snapshots[6]):],[call("",.30)])
                self.assertAlmostEqual(cfg["measured_speed"],28.,delta=.4)
            else:
                with self.assertRaisesRegex(RuntimeError,"После измерения"):
                    startup.claim(io,cfg,capture,Mock())
                self.assertEqual(len(snapshots),10)
                self.assertEqual(io.hold.call_args_list[len(snapshots[6]):],[call("",.30)]*3)
                self.assertNotIn("measured_speed",cfg)
                self.assertFalse(any(c.args[0] in {"W","E"} for c in io.hold.call_args_list))
        return io

    def test_transient_post_calibration_miss_requires_fresh_strict_frame(self):
        self.run_replay(recover=True)

    def test_persistent_miss_remains_a_safe_bounded_stop(self):
        self.run_replay(recover=False)
