"""Offline tests for temporal distant-row evidence, not steering."""
import unittest

import numpy as np

import pads
from experiments.terminal_row_hysteresis import distant_boxes,replay


def synthetic(kind="thin",dx=0,dy=0):
    f=np.zeros((1040,1280,3),np.uint8)
    for x,y in ((180,328),(450,331)):
        h=20 if kind!="round_disc" else 58
        x+=dx;y+=dy
        value=165 if kind=="dark_disc" else 242
        f[y:y+h,x:x+130]=value
        if kind!="corridor":
            f[y+h:y+h+16,x:x+130]=(10,180,220)
    return f


def sample(i,kind="thin",dx=0,dy=0,scene="road",score=.65,t=None):
    shot=synthetic(kind,dx,dy)
    return {"frame":i,"time_s":(277+i*.34 if t is None else t),"scene":scene,
            "scene_score":score,"distant_row":pads.distant_row(shot),
            "distant_boxes":distant_boxes(shot)}


class DistantRowHysteresisTests(unittest.TestCase):
    def test_two_latest_exact_pairs_confirm_continuity_without_actuation(self):
        result=replay([sample(1),sample(2,dx=2,dy=1)])
        self.assertEqual(result["status"],"stable_latest_distant_pair")
        self.assertEqual(result["frame_indices"],[1,2])
        self.assertEqual([x[:2] for x in result["last_pair_xywh_rim"]],[(182,329),(452,332)])
        self.assertIs(result["action_authorized"],False)
        self.assertEqual(replay([sample(1)])["status"],"insufficient_current_pair")

    def test_later_road_veto_invalidates_prior_pair_even_with_near_contour(self):
        bad={**sample(3,kind="round_disc",score=.89),"pad_row_y":707.45}
        self.assertEqual(replay([sample(1),sample(2),bad]),
                         {"status":"road_veto","action_authorized":False})
        one_after=replay([sample(1),sample(2),bad,sample(4)])
        self.assertEqual(one_after["status"],"insufficient_current_pair")
        two_after=replay([sample(1),sample(2),bad,sample(4),sample(5)])
        self.assertEqual(two_after["frame_indices"],[4,5])
        self.assertFalse(two_after["action_authorized"])

    def test_dark_round_discs_and_corridor_stripes_fail_stock_shape_or_rim(self):
        for bad in ("dark_disc","round_disc","corridor"):
            with self.subTest(bad=bad):
                x=sample(1,kind=bad)
                self.assertFalse(x["distant_row"])
                self.assertEqual(x["distant_boxes"],[])
                self.assertEqual(replay([x,{**x,"frame":2,"time_s":278.}])["status"],
                                 "insufficient_current_pair")

    def test_reject_stale_relabelled_or_shifted_pairs(self):
        x=sample(1)
        self.assertEqual(replay([x,{**x,"frame":2}])["status"],"nonfresh_observation")
        self.assertEqual(replay([x,{**x,"time_s":278.}])["status"],"nonfresh_observation")
        for other in (sample(2,dx=20),sample(2,dy=11),sample(2,t=280.)):
            self.assertEqual(replay([x,other])["status"],"insufficient_current_pair")

    def test_no_invented_alternative_pairs_from_bool_only_or_ambiguous_geometry(self):
        first,second=sample(1),sample(2)
        for row in (first,second):
            row["distant_boxes"].append((780,331,130,20,226.7))
        self.assertEqual(replay([first,second])["status"],"insufficient_current_pair")
        first,second=sample(1),sample(2)
        for row in (first,second):row.pop("distant_boxes")
        self.assertFalse(replay([first,second])["action_authorized"])
