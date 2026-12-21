"""Regression replays of the exact spent-gap, no-input terminal recapture."""
import unittest
from unittest.mock import Mock, call, patch

import numpy as np

import pads
import pine
from experiments.terminal_detour_trace import TerminalDetourTrace


def dark():
    return np.zeros((1040,1280,3),np.uint8)


def distant(dx=0,dy=0):
    shot=dark()
    for x,y in ((180+dx,328+dy),(450+dx,331+dy)):
        shot[y:y+20,x:x+130]=242
        shot[y+20:y+36,x:x+130]=(10,180,220)
    return shot


def near(dx=0,dy=0):
    shot=dark()
    shot[590+dy:620+dy,745+dx:895+dx]=242
    shot[620+dy:665+dy,725+dx:915+dx]=(10,180,220)
    return shot


class PassiveSpentGapReplay(unittest.TestCase):
    def run_case(self, additions, success=False, first_two=None, veto_new=None,
                 spent=True, gap_failed=True, latest_road=True):
        first_two=[distant(),distant(2,1)] if first_two is None else first_two
        gap=dark()
        contradict=near()
        terminal=[*first_two,contradict]
        normal=[dark() for _ in range((1+7) if gap_failed else (26+7))]
        if gap_failed:normal[0]=gap
        reads=Mock(side_effect=normal+terminal+additions)
        io=Mock()
        log=[]
        def scene(shot):
            if (shot is contradict and latest_road) or shot is veto_new:
                return "road",.895
            if any(shot is old for old in first_two):
                return "road",.65
            return "hive",.93
        with patch.object(pine,"hint",return_value=False), \
             patch.object(pine,"hive_gap",side_effect=lambda f:f is gap), \
             patch.object(pine.scene,"predict",side_effect=scene), \
             patch.object(pine,"blue_end",return_value=False):
            if success:
                pine.approach_pads(io,{"base_speed":28,"speed":28},reads,log.append,not spent)
            else:
                with self.assertRaisesRegex(RuntimeError,"Не вижу ряд площадок. Сохраняю пыльцу"):
                    pine.approach_pads(io,{"base_speed":28,"speed":28},reads,log.append,not spent)
        return reads.call_count,io.hold.call_args_list,log

    def test_latest_two_current_near_rows_allow_stock_next_phase_no_added_keys_or_holds(self):
        self.assertTrue(pads.distant_row(distant()))
        self.assertTrue(465<pads.row(near())<740)
        n,holds,log=self.run_case([near(),near(2,1)],success=True)
        self.assertEqual(n,13)  # 1 trigger + 7 gap retreats + 3 old + 2 passive
        self.assertEqual(holds,[call("W",.86),call("",.45)]+[call("S",.19),call("",.25)]*7+[call("",.30)]*3)
        recap=[m for m in log if "повторно подтверждены" in m]
        self.assertEqual(len(recap),1)

    def test_no_proof_preserves_original_exact_key_log_and_bounded_safe_stop(self):
        baseline=self.run_case([],first_two=[distant(),distant(21,0)])
        self.assertEqual(baseline[0],11)
        for tail,want,options in (
                ([dark()],12,{}),
                ([near(),dark()],13,{}),
                ([near(),near(31,0)],13,{}),
                ([near(),near(0,15)],13,{}),
                ([distant()],12,{})):
            with self.subTest(want=want):
                ncalls,holds,_=self.run_case(tail,**options)
                self.assertEqual(ncalls,want)
                self.assertEqual(holds,baseline[1])
        bad=near()
        ncalls,holds,_=self.run_case([near(),bad],veto_new=bad)
        self.assertEqual(ncalls,13)
        self.assertEqual(holds,baseline[1])
        same=near()
        self.assertEqual(self.run_case([same,same])[0],13)

    def test_not_spent_unfailed_gap_no_latest_road_or_stale_old_stays_stock(self):
        fresh=distant()
        self.assertEqual(self.run_case([],first_two=[fresh,fresh])[0],11)
        self.assertEqual(self.run_case([],gap_failed=False)[0],36)
        # No high-confidence road and no stock near row must still take the original stop.
        # Exercise the isolated helper to avoid the deliberately unchanged stock near guard.
        t=[(distant(),"road",.65,None),(distant(),"road",.70,None),(dark(),"tree",.7,None)]
        capture=Mock()
        self.assertFalse(pine.recapture_spent_gap_row(capture,t))
        capture.assert_not_called()
        # A regular non-spent terminal run with no distant pair preserves branch and bound.
        with patch.object(pine,"field_fence",return_value=False), \
             patch.object(pine,"red_field",return_value=False), \
             patch.object(pine,"red_shop",return_value=False), \
             patch.object(pine,"right_platform",return_value=False):
            result=self.run_case([],first_two=[dark(),dark()],spent=False)
        self.assertEqual(result[0],11)

    def test_terminal_report_keeps_exact_initial_three_after_passive_reads(self):
        trace=TerminalDetourTrace(lambda:True,lambda:0.)
        trace.begin(1)
        one,two,third=distant(),distant(2),near()
        for f in (one,two,third):trace.observe(f)
        trace.note("Ищу ориентиры • test")
        trace.observe(near())
        trace.observe(near(2))
        trace.select(third,False)
        [record]=trace.records
        self.assertIs(record[1][0][1],one)
        self.assertIs(record[1][1][1],two)
        self.assertIs(record[1][2][1],third)
        self.assertEqual(record[0]["selected_frame"],3)
