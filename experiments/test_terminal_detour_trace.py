"""Offline checks for scalar-only terminal approach evidence."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np

import pine
from experiments.terminal_detour_trace import TerminalDetourTrace, red_shop_geometry


def evidence(kind):
    frame=np.zeros((1040,1280,3),np.uint8)
    if kind in ("true_side","side_missing_floor"):
        frame[90:365,995:]=(12,15,145)
        frame[550:840,1080:]=125
        if kind=="true_side":
            frame[660:925,:390]=(15,195,225)
    if kind=="true_front":
        frame[95:435,400:830]=(12,15,145)
        frame[390:610,:365]=(15,195,225)
        frame[80:580,890:1240]=125
    return frame


class TerminalDetourTraceTests(unittest.TestCase):
    def test_scalar_geometry_matches_stock_predicate(self):
        for case,want in (("true_side",True),("true_front",True),
                          ("side_missing_floor",False),("empty",False)):
            with self.subTest(case=case):
                f=evidence(case)
                geom=red_shop_geometry(f)
                self.assertEqual(bool(pine.red_shop(f)),want)
                self.assertEqual(geom["side_path"] or geom["front_path"],want)
                if case=="side_missing_floor":
                    self.assertTrue(geom["rois"]["side_wall"]["passes"])
                    self.assertTrue(geom["rois"]["side_ledge"]["passes"])
                    self.assertFalse(geom["rois"]["side_left_floor"]["passes"])
                    self.assertIsNone(geom["rois"]["side_left_floor"]["mask_bbox_xywh"])
                if case=="true_side":
                    self.assertEqual(geom["rois"]["side_left_floor"]["mask_bbox_xywh"],[0,660,390,265])

    def test_real_terminal_branch_preserves_reads_holds_and_failure(self):
        def replay(enabled):
            io=Mock()
            frames=[evidence("empty") for _ in range(33)]+[
                evidence("side_missing_floor"),evidence("side_missing_floor"),evidence("empty")]
            grab=Mock(side_effect=frames)
            timestamps=iter(n/5 for n in range(200))
            trace=TerminalDetourTrace(lambda:True,lambda:next(timestamps)) if enabled else None
            msgs=[]
            if trace: trace.begin(1)
            def observe():
                shot=grab()
                if trace: trace.observe(shot)
                return shot
            def log(s):
                msgs.append(s)
                if trace: trace.note(s)
            original_detour=pine.detour
            def detour(control,cfg,grab,report,shot,allow_detour):
                if trace: trace.select(shot,allow_detour)
                return original_detour(control,cfg,grab,report,shot,allow_detour)
            with patch("pine.hint",return_value=False),patch("pine.hive_gap",return_value=False), \
                 patch("pads.row",return_value=None),patch("pads.distant_row",return_value=False), \
                 patch("pine.scene.predict",return_value=("hive",.55)), patch("pine.detour",detour):
                with self.assertRaisesRegex(RuntimeError,"Не вижу ряд площадок. Сохраняю пыльцу"):
                    pine.approach_pads(io,{"base_speed":28,"speed":28},observe,log,True)
            return trace,grab.call_count,io.hold.call_args_list,msgs
        trace,num,holds,msgs=replay(True)
        off,num_off,holds_off,msgs_off=replay(False)
        self.assertIsNone(off)
        self.assertEqual((num,holds,msgs),(num_off,holds_off,msgs_off))
        self.assertEqual(num,36)
        self.assertFalse(any("E" in call.args[0].split() for call in holds))
        with tempfile.TemporaryDirectory() as d:
            trace.export(d)
            self.assertEqual(sorted(p.name for p in Path(d).iterdir()),["terminal-detours.json"])
            [record]=json.loads((Path(d)/"terminal-detours.json").read_text())
        self.assertEqual(record["selected_frame"],3)
        self.assertIn("row_approach_s",record["route_timing_s"])
        self.assertIn("wall_retreat_s",record["route_timing_s"])
        self.assertEqual([row["frame"] for row in record["samples"]],[1,2,3])
        self.assertTrue(record["samples"][0]["red_shop_geometry"]["rois"]["side_wall"]["passes"])
        self.assertFalse(record["samples"][0]["red_shop_geometry"]["rois"]["side_left_floor"]["passes"])

    def test_selection_requires_exact_reference_scope_and_enforces_bound(self):
        f=[evidence("empty") for _ in range(3)]
        scope=False
        trace=TerminalDetourTrace(lambda:scope,lambda:0.)
        trace.begin(2)
        for shot in f: trace.observe(shot)
        trace.note("Ищу ориентиры • action")
        trace.select(f[0],True)
        scope=True
        trace.note("Ищу ориентиры • action")
        trace.select(f[0].copy(),True)
        self.assertEqual(trace.records,[])
        for _ in range(4):
            trace.note("Ищу ориентиры • action")
            trace.select(f[1],True)
        self.assertEqual(len(trace.records),2)
        self.assertTrue(all(row[0]["selected_frame"]==2 for row in trace.records))


if __name__=="__main__":
    unittest.main()
