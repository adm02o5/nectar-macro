"""Return regression built from observed log phases, not a retained game frame."""
import unittest
from contextlib import ExitStack
from unittest.mock import Mock, call, patch

import numpy as np
import pine


class ReturnReplay(unittest.TestCase):
    def setUp(self):
        self.cfg={"speed":28.5,"base_speed":28,"return_to_hive":pine.BACK}
        self.io=Mock()
        self.log=[]
        h,w=1040,1280
        self.fence=np.zeros((h,w,3), np.uint8)
        self.wall=np.full((h,w,3), 38, np.uint8)
        self.gap=np.full((h,w,3), 26, np.uint8)
        self.row=np.full((h,w,3), 72, np.uint8)
        self.own=np.full((h,w,3), 85, np.uint8)

    def simulate(self, frames, goal=None):
        frames=iter(frames)
        def frame():
            try:
                return next(frames)
            except StopIteration:
                self.fail("Synthetic return replay ran past the bounded trace")
        with ExitStack() as stack:
            stack.enter_context(patch("pine.hint",side_effect=lambda f,n:f is goal and n=="honey"))
            stack.enter_context(patch("pine.hive_gap",side_effect=lambda f:f is self.gap))
            stack.enter_context(patch("pine.near_fence",side_effect=lambda f:f is self.fence))
            stack.enter_context(patch("pads.row",side_effect=lambda f:610 if f is self.row else None))
            for predicate in ("meadow","leaderboard","blue_end","right_wall"):
                stack.enter_context(patch("pine."+predicate,return_value=False))
            return pine.search(self.io,self.cfg,frame,self.log.append)

    def assert_no_reset_or_conversion(self):
        keys=[set(c.args[0].split()) for c in self.io.hold.call_args_list]
        self.assertTrue(all(not any(key in {"ESC","R","E","ENTER"} for key in seq)
                            for seq in keys))

    def test_fence_wall_gap_unconfirmed_stops_without_reset(self):
        # Fence, first repeat-stillness trigger, gap without row after all seven
        # retreat frames, and second repeat-stillness trigger.
        trace=[self.fence] + [self.wall]*3 + [self.gap]*8 + [self.wall]*6
        with self.assertRaisesRegex(RuntimeError,"без Reset"):
            self.simulate(trace)
        self.assertTrue(self.log[1].startswith("Вижу ограду"))
        self.assertIn("Нет движения у ульев • отхожу от стены",self.log)
        self.assertIn("Между ульями • отхожу до появления площадок",self.log)
        self.assertEqual(self.io.hold.call_args_list.count(call("S",.19)),7)
        self.assertEqual(self.io.hold.call_args_list.count(call("D",.36)),2)
        self.assert_no_reset_or_conversion()

    def test_second_left_stall_can_reach_owned_hive_to_right(self):
        # Wall simulation from the independent navigation replay: only an
        # actual plain right step makes the real own-hive prompt visible.
        def trace():
            yield self.fence
            for _ in range(14):
                if call("D",.36) in self.io.hold.call_args_list:
                    yield self.own
                else:
                    yield self.wall
        self.simulate(trace(),goal=self.own)
        self.assertEqual(self.io.hold.call_args_list.count(call("D",.36)),1)
        self.io.hold.assert_called_with("",.24)
        self.assert_no_reset_or_conversion()

    def test_recovered_left_then_stalled_right_uses_trace_and_stops(self):
        # Left encounters one wall, recovers and walks the remainder of
        # the bounded left sweep. The independently static right wall then
        # inherits the spent retreat, matching the second live cycle.
        moved=np.full_like(self.row,128)  # visibly different, not another stalled frame
        left=[self.wall]*3+[self.row,moved]*8+[self.row]
        right=[self.wall]*3
        with self.assertRaisesRegex(RuntimeError,"без Reset"):
            self.simulate(left+right)
        self.assertTrue(any("направление A, шаг 3/20" in line for line in self.log))
        final=next(line for line in self.log if "отход уже использован" in line)
        self.assertIn("проход D, шаг 3/24",final)
        self.assertIn("использован на A",final)
        self.assertFalse(any("Путь слева заблокирован" in line for line in self.log))
        self.assertEqual(self.io.hold.call_args_list.count(call("S",.32)),1)
        self.assertEqual(self.io.hold.call_args_list.count(call("D",.36)),2)
        self.assert_no_reset_or_conversion()

    def test_own_hive_requires_two_fresh_prompt_reads(self):
        trace=[self.fence,self.own,self.wall,self.own,self.own]
        self.simulate(trace,goal=self.own)
        self.assertEqual(self.io.hold.call_args_list.count(call("",.24)),2)
        self.assert_no_reset_or_conversion()
