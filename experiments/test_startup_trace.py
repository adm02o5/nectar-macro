"""Sanitized startup diagnostic topology; no game, socket, or input."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, call, patch

import numpy as np
import startup
from experiments.startup_trace import StartupTrace, geometry


def pads(y=382, shift=0, slope=0, width=120):
    f=np.zeros((1040,1280,3),np.uint8)
    for x in (165,400,640,875,1105):
        top=y+round((x-640)*slope)
        x=x+shift
        f[top:top+27,x-width//2:x+width//2]=255
    return f


class StartupTraceTest(unittest.TestCase):
    def test_wide_row_reveals_vertical_drift_without_accepting_it(self):
        before=geometry(pads())
        after=geometry(pads(y=445, slope=.026,width=136))
        self.assertEqual(len(before["tight_boxes"]),5)
        self.assertFalse(after["tight_boxes"])
        a,b=before["wide_row_clue"],after["wide_row_clue"]
        self.assertGreater(b["median_y"]-a["median_y"],60)
        self.assertGreater(b["median_box_width"],a["median_box_width"])
        self.assertAlmostEqual(b["row_slope"],.026,places=2)

    def test_traces_exact_stock_reads_on_persistent_failure_no_extra_movement(self):
        io=Mock(x=640,y=520)
        base=pads()
        displaced=pads(shift=-68)
        after=pads(y=450)
        captures=[base,base,base,base,displaced,after,after,after,after,after]
        source=Mock(side_effect=captures)
        trace=StartupTrace(lambda:True,lambda:4.5)
        cal,spawn=startup.movespeed.calibrate,startup.spawn
        with patch("startup.vision.check_game",side_effect=lambda f:f), \
             patch("startup.pine.hint",return_value=False), \
             patch.object(startup.movespeed,"calibrate",lambda control,shot:trace.calibrate(cal,control,shot)), \
             patch.object(startup,"spawn",lambda frame:trace.spawn(spawn,frame)):
            with self.assertRaisesRegex(RuntimeError,"После измерения"):
                startup.claim(io,{"hive":4,"speed":28,"auto_speed":True},source,Mock())
        self.assertEqual(source.call_count,len(captures))
        self.assertEqual(io.hold.call_args_list[-3:],[call("",.30)]*3)
        self.assertEqual([r for r,*_ in trace.frames],
                         [*StartupTrace.cal_roles,*StartupTrace.post_roles])
        np.testing.assert_array_equal(trace.frames[0][3],base)
        np.testing.assert_array_equal(trace.frames[1][3],displaced)
        np.testing.assert_array_equal(trace.frames[2][3],after)
        self.assertEqual([passed for _,_,passed,_ in trace.frames[3:]],[False]*4)
        with tempfile.TemporaryDirectory() as root:
            trace.export(root)
            self.assertEqual(len(list(Path(root).glob("*.png"))),7)

    def test_acceptance_ends_observation_and_unverified_source_records_nothing(self):
        frame=pads()
        read=Mock(return_value=frame)
        calibration=lambda io,shot:shot() is frame
        denied=StartupTrace(lambda:False)
        self.assertTrue(denied.calibrate(calibration,None,read))
        self.assertTrue(denied.spawn(startup.spawn,frame))
        self.assertFalse(denied.frames)
        good=StartupTrace(lambda:True)
        self.assertTrue(good.calibrate(calibration,None,read))
        for _ in range(10):self.assertTrue(good.spawn(startup.spawn,frame))
        self.assertEqual([f[0] for f in good.frames],["before-D","first-postcal-check"])
