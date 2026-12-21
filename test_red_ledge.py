"""Synthetic, public regression frames. No account screenshots required."""
import cv2
import numpy as np
import unittest
from unittest.mock import Mock,patch

import pine
import startup
from red_ledge import confirmed_side, shifted_edge


def corner(offset=0):
    frame=np.zeros((1040,1280,3),np.uint8)
    frame[660:925,:390]=(18,175,215)
    frame[90:365,995:]=(12,20,140)
    for y in range(355,872):
        x=round(460+528-.182*(y-355)+offset)
        frame[y,x-136:x]=125
        frame[y,x:]=(12,20,140)
    return frame


class RedCorner(unittest.TestCase):
    def test_distinct_frames_and_last_match_required(self):
        first=corner()
        blank=np.zeros_like(first)
        self.assertTrue(confirmed_side([first,blank,corner(4)]))
        self.assertFalse(confirmed_side([first,blank,first]))
        self.assertFalse(confirmed_side([first,corner(),blank]))
        self.assertFalse(confirmed_side([blank,blank,first]))
        self.assertFalse(confirmed_side([corner(-32),blank,corner(12)]))
        for roi in (np.s_[660:925,:390],np.s_[90:365,995:],np.s_[355:872,460:1216]):
            missing=first.copy()
            missing[roi]=0
            self.assertIsNone(shifted_edge(missing))

    def test_only_one_recovery_and_no_reset(self):
        io=Mock()
        f=corner()
        self.assertFalse(pine.red_shop(f))
        with patch("pine.hint",return_value=False),patch("pine.hive_gap",return_value=False), \
             patch("pads.row",return_value=None),patch("pads.distant_row",return_value=False), \
             patch("pine.scene.predict",return_value=("hive",.54)),patch("pine.route") as move:
            with self.assertRaisesRegex(RuntimeError,"Сохраняю пыльцу"):
                pine.approach_pads(io,dict(base_speed=28,speed=28),f.copy,Mock())
            move.assert_called_once()
            self.assertEqual(move.call_args.args[2],pine.steps("A+SPACE/.15 A/2.5 W+SPACE/.15 W/1.1"))

    def test_claim_waits_while_pollen_is_converting(self):
        io=Mock()
        shots=iter(["claim"]*2+["stop"]*36+["idle"])
        with patch("pine.hint",side_effect=lambda f,k:f==k),patch("pine.empty",return_value=False):
            self.assertTrue(startup.try_claim(io,lambda:next(shots),2,Mock()))
        self.assertEqual([c.args[0] for c in io.hold.call_args_list if c.args[0]],["E"])
