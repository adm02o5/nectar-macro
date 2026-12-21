"""Offline contrast tests for the red-wall/gray-ledge hypothesis."""
from pathlib import Path
import unittest

import cv2
import numpy as np

from experiments.side_ledge_geometry import corroboration,full_frame_candidate,ledge_boundary


RED=(12,20,140)
GRAY=(125,125,125)
GOLD=(18,175,215)


def mock_crop(mode):
    img=np.full((258,378,3),(35,50,72),np.uint8)
    for y in range(48,220):
        # In native coordinates the edge is angled and left of x1080.
        x=round(264-.182*y)
        if mode=="translated":x+=31
        if mode=="flat":x=247
        img[y,x:]=RED
        if mode=="gappy" and y%24<13:continue
        if mode=="right_separated":
            img[y,x-72:x-16]=GRAY
        elif mode not in ("tree","no_ledge"):
            img[y,x-65:x]=GRAY
        if mode=="tree":img[y,x-65:x]=(20,90,20)
        if mode=="road":img[y,x:]=GRAY
        if mode=="hive":img[y,x:min(378,x+36)]=GRAY
    return img


class ShiftedSideLedgeTest(unittest.TestCase):
    def test_geometric_relation_rejects_disconnected_or_shifted_color_blocks(self):
        self.assertTrue(ledge_boundary(mock_crop("matches"))["matches"])
        for label in ("translated","flat","gappy","right_separated","tree","road","hive","no_ledge"):
            with self.subTest(label=label):
                self.assertFalse(ledge_boundary(mock_crop(label))["matches"])

    def test_native_candidate_still_requires_independent_gold_and_red_rois(self):
        f=np.zeros((1040,1280,3),np.uint8)
        f[355:872,460:1216]=cv2.resize(mock_crop("matches"),(756,517),interpolation=cv2.INTER_NEAREST)
        self.assertTrue(full_frame_candidate(f,.98,.9938)["matches"])
        for bad in ((.1,.99),(.98,.2),(.42,.58)):
            self.assertFalse(full_frame_candidate(f,*bad)["eligible"])

    def test_candidate_must_recur_and_agree_before_even_score_only_corroboration(self):
        positive={"eligible":True,"matches":True,"border_slope":-.182,"border_x_at_y100":242.}
        s=[{**positive,"elapsed_s":1.},{**positive,"elapsed_s":1.35}]
        self.assertTrue(corroboration(s))
        self.assertFalse(corroboration(s[:1]))
        for key,value in (("elapsed_s",1.0),("elapsed_s",3.0),("border_slope",-.23),
                          ("border_x_at_y100",260.),("matches",False),("eligible",False)):
            self.assertFalse(corroboration([s[0],{**s[1],key:value}]))

    def test_retained_two_failures_repeat_located_gray_red_geometry_not_earlier_frames(self):
        dirs=["184351","192153","181915"]
        groups=[sorted((Path(__file__).parent/f"live-three-cycle-20261220-{suffix}").glob("c*-return-*.png"))
                for suffix in dirs]
        if not all(len(rows)==3 for rows in groups):
            self.skipTest("Private scoped return crops unavailable")
        for index,expect in enumerate(([False,False,True],[False,False,True],[False,False,False])):
            actual=[ledge_boundary(cv2.imread(str(path)))["matches"] for path in groups[index]]
            self.assertEqual(actual,expect)
