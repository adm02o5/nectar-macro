"""Offline coverage for bounded, privacy-reduced startup center tiles."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

import startup
from experiments.startup_center_tiles import PALETTE, anchor, predicted_center, summarize
from experiments.startup_trace import StartupTrace, geometry
from experiments.test_startup_trace import pads


def render(kind):
    f=pads()
    view=f[382:409,580:700]
    colors={"dim":(189,194,195),"occluded":(90,58,16),"clear":(255,255,255)}
    view[:]=colors[kind]
    return f


class StartupCenterTilesTests(unittest.TestCase):
    def test_clear_dim_and_occluded_distinct_masks_without_deciding(self):
        rows={}
        for name in ("clear","dim","occluded"):
            tiles,data=summarize(render(name),(640,396))
            self.assertEqual(tiles.shape,(4,10,3))
            self.assertEqual(data["source_roi_xyxy"],[560,372,720,420])
            rows[name]=data["masks"]
        self.assertEqual(rows["clear"]["stock_210"]["longest_row_run_px"],120)
        self.assertEqual(rows["dim"]["stock_210"]["longest_row_run_px"],0)
        self.assertEqual(rows["dim"]["neutral_185"]["longest_row_run_px"],120)
        self.assertEqual(rows["occluded"]["neutral_165"]["longest_row_run_px"],0)

    def test_outside_region_cannot_change_artifact_and_text_strokes_discarded(self):
        f=render("occluded")
        a,adata=summarize(f,(640,396))
        f[:300]=255
        f[470:]=255
        f[:,900:]=255
        b,bdata=summarize(f,(640,396))
        np.testing.assert_array_equal(a,b)
        self.assertEqual(adata,bdata)
        # Thin isolated glyph-size strokes cannot appear as glyphs in tile images or components.
        for x in range(564,715,10):
            f[374:380,x]=255
            f[374,x:x+5]=255
        c,cdata=summarize(f,(640,396))
        np.testing.assert_array_equal(a,c)
        self.assertFalse(cdata["masks"]["stock_210"]["components_roi_xywh_area"])
        self.assertTrue(set(map(tuple,c.reshape(-1,3))) <= set(map(tuple,PALETTE)))

    def test_center_prediction_refuses_unbracketed_or_drifted_flanks(self):
        reference=anchor(geometry(pads())["tight_boxes"])
        self.assertEqual(predicted_center(reference,geometry(render("occluded"))["tight_boxes"]),(640,395.5))
        self.assertIsNone(predicted_center(reference,geometry(pads(shift=20))["tight_boxes"]))
        self.assertIsNone(predicted_center(reference,[box for box in reference[1] if box[0]<600]))
        self.assertIsNone(summarize(pads(),(900,396)))

    def run_stock(self,enabled,source):
        io=Mock(x=640,y=520)
        regular=pads()
        # Night detection accepts aligned dim discs. Cover all stationary
        # retries with a genuinely occluded center instead.
        after=render("occluded")
        self.assertTrue(startup.spawn(render("dim")))
        self.assertFalse(startup.spawn(after))
        captures=[regular]*4+[pads(shift=-68)]+[after]*5
        read=Mock(side_effect=captures)
        trace=StartupTrace(source,lambda:5.,center_tiles=enabled)
        cal,spawn=startup.movespeed.calibrate,startup.spawn
        with patch("startup.vision.check_game",side_effect=lambda img:img), \
             patch("startup.pine.hint",return_value=False), \
             patch.object(startup.movespeed,"calibrate",lambda control,shot:trace.calibrate(cal,control,shot)), \
             patch.object(startup,"spawn",lambda img:trace.spawn(spawn,img)):
            with self.assertRaisesRegex(RuntimeError,"После измерения"):
                startup.claim(io,{"hive":3,"speed":28,"auto_speed":True},read,Mock())
        return trace,read.call_count,io.hold.call_args_list

    def test_opt_in_exports_six_tiles_and_same_stock_capture_and_input(self):
        on,n,holds=self.run_stock(True,lambda:True)
        off,n2,holds2=self.run_stock(False,lambda:True)
        self.assertEqual((n,holds),(n2,holds2))
        denied,_,_=self.run_stock(True,lambda:False)
        with tempfile.TemporaryDirectory() as d0,tempfile.TemporaryDirectory() as d1, \
             tempfile.TemporaryDirectory() as d2:
            on.export(d0)
            off.export(d1)
            denied.export(d2)
            data=json.loads((Path(d0)/"center-pad-metrics.json").read_text())
            self.assertEqual(len(data["samples"]),6)
            self.assertTrue(data["decision_unchanged"])
            self.assertNotIn("after-D",[row["phase"] for row in data["samples"]])
            for row in data["samples"]:
                pic=cv2.imread(str(Path(d0)/row["tile_artifact"]))
                self.assertEqual(pic.shape,(32,80,3))
                self.assertTrue(set(map(tuple,pic.reshape(-1,3)))<=set(map(tuple,PALETTE)))
            self.assertFalse(list(Path(d1).glob("center-pad-*")))
            self.assertFalse(list(Path(d2).glob("center-pad-*")))


if __name__=="__main__":
    unittest.main()
