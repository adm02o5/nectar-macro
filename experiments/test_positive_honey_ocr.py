"""Exact retained HUD replay and safe-only positive fallback checks."""
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np
from experiments import live_three_cycle as live


class PositiveHoneyRead(unittest.TestCase):
    def setUp(self):
        self.frame=np.zeros((1040,1280,3),np.uint8)

    def test_recorded_red_bar_two_frames_strict_still_rejects_but_only_agreed_positive_returns(self):
        root=live.ROOT/"experiments/live-three-cycle-20261220-184021"
        paths=[root/f"initial-{n}-{region}.png" for n in (1,2) for region in ("hud","prompt")]
        if not all(p.is_file() for p in paths):
            self.skipTest("Private cropped replay unavailable")
        expected=(2375756,2777531)
        for n in (1,2):
            f=self.frame.copy()
            f[30:51,695:923]=cv2.imread(str(root/f"initial-{n}-hud.png"))
            f[55:155,415:867]=cv2.imread(str(root/f"initial-{n}-prompt.png"))
            self.assertEqual(live.optical_prompt(f),"Make Honey")
            self.assertEqual(live.count_passes(f),(None,expected))
            self.assertIsNone(live.strict_count(f))  # unchanged Reset path
            self.assertEqual(live.positive_honey_read(f,(None,expected)),expected)

    def test_two_conflicting_original_reads_or_zero_cannot_call_candidate(self):
        with patch.object(live,"count_passes") as candidate, patch.object(live,"optical_prompt") as prompt:
            for passes in (((11,100),(12,100)), ((0,100),None),(None,None)):
                self.assertIsNone(live.positive_honey_read(self.frame,passes))
        candidate.assert_not_called()
        prompt.assert_not_called()

    def test_must_have_exact_make_honey_without_stop_and_alternatives_match(self):
        with patch.object(live.pine,"empty",return_value=False), \
             patch.object(live.pine,"hint",side_effect=lambda _f,key:key=="honey"), \
             patch.object(live,"optical_prompt",return_value=None) as prompt, \
             patch.object(live,"count_passes",return_value=((12,100),(12,100))) as passes:
            self.assertIsNone(live.positive_honey_read(self.frame,((11,100),None)))
            passes.assert_not_called()
            prompt.return_value="Make Honey"
            self.assertIsNone(live.positive_honey_read(self.frame,((11,100),None)))
            passes.return_value=((11,100),(11,100))
            self.assertEqual(live.positive_honey_read(self.frame,((11,100),None)),(11,100))
            with patch.object(live.pine,"hint",return_value=True):
                self.assertIsNone(live.positive_honey_read(self.frame,((11,100),None)))

    def test_consecutive_conflicting_positive_values_do_not_advance(self):
        io=Mock()
        data=lambda n: {"count":(n,100),"empty":False,"honey":True,"stop":False}
        samples=Mock(side_effect=[data(11),data(12),data(12)])
        self.assertEqual(live.stationary_preflight(io,samples,lambda:0),"old-pollen")
        self.assertEqual(samples.call_count,3)
        self.assertTrue(all(hold.args==("",.55) for hold in io.hold.call_args_list))
