"""Post-A one-column split regression: measured geometry and independent negatives."""
import unittest
from unittest.mock import Mock, patch

import numpy as np

import movespeed
import startup
from startup_split import verified_split_center


# Exact canted-free rectangle bounds recorded 20:14 on the dedicated test:
# diagnostic numbers, not retained raw game pixels.
BEFORE=[(338,382,126,28),(576,382,120,28),(809,382,125,28)]
DURING=[(268,379,128,28),(508,379,120,28),(742,379,123,28),(972,379,134,28)]
NEIGHBORS=[(340,382,125,28),(811,382,125,28),(1039,382,139,28)]
FRAGMENTS=[(578,382,60,28),(639,382,59,28)]


def frame(boxes):
    f=np.zeros((1040,1280,3),np.uint8)
    for x,y,w,h in boxes:
        f[y:y+h,x:x+w]=255
    return f


def fixture(fragments=FRAGMENTS):
    calib=[frame(BEFORE),frame(DURING),frame(NEIGHBORS+fragments)]
    checks=[frame(NEIGHBORS+fragments) for _ in range(4)]
    return calib,checks


def speed(calib):
    return movespeed.estimate(*map(movespeed.plates,calib))


class StartupSplitProofTest(unittest.TestCase):
    def test_exact_observed_geometry_proves_just_the_split_and_leaves_stock_detector_false(self):
        c,p=fixture()
        self.assertTrue(startup.spawn(c[0]))
        self.assertFalse(any(startup.spawn(f) for f in p))
        self.assertEqual(speed(c),28.5)
        self.assertTrue(verified_split_center(c,p,28.5))

    def test_rejects_wider_gap_or_fragments_misaligned_and_missing(self):
        for broken in ([(578,382,59,28),(640,382,58,28)],
                       [(578,382,60,28),(639,386,59,28)],
                       [(578,382,60,28)],[],[(578,382,30,28),(609,382,29,28),(639,382,59,28)]):
            with self.subTest(boxes=broken):
                c,p=fixture(broken)
                self.assertFalse(verified_split_center(c,p,speed(c)))

    def test_rejects_dim_and_nonfacing_fragment_edges(self):
        for tag in ("dim","dotted_facing_edge"):
            with self.subTest(tag=tag):
                c,p=fixture()
                for f in (c[2],*p):
                    if tag=="dim":
                        f[382:410,578:698]=np.minimum(f[382:410,578:698],205)
                    else:
                        f[382:410,637]=0
                        f[382:410,639]=0
                        f[396,637]=255
                        f[396,639]=255
                self.assertFalse(verified_split_center(c,p,speed(c)))

    def test_rejects_wrong_pose_uniform_pitch_alias_or_missing_motion(self):
        c,p=fixture()
        p[-1]=np.roll(p[-1],20,axis=1)
        self.assertFalse(verified_split_center(c,p,speed(c)))
        c,p=fixture()
        self.assertFalse(verified_split_center(c,p,None))
        c[1]=c[0].copy()
        self.assertFalse(verified_split_center(c,p,28.5))
        c,p=fixture()
        c[0]=frame([(341,382,120,28),(576,382,120,28),(812,382,120,28)])
        self.assertFalse(verified_split_center(c,p,speed(c)))

    def test_newest_different_or_stale_read_does_not_reuse_older_positive_frames(self):
        c,p=fixture()
        p[-1]=frame(NEIGHBORS)
        self.assertFalse(verified_split_center(c,p,speed(c)))
        c,p=fixture()
        p[-1]=p[-2]
        self.assertFalse(verified_split_center(c,p,speed(c)))

    def replay_claim(self,clean=False,owned=True,bad_last=False):
        c,p=fixture()
        if clean:
            c[2][382:410,638]=255
            p[0][382:410,638]=255
            p=p[:1]
        if bad_last:p[-1]=frame(NEIGHBORS)
        claim=object()
        proof=object()
        sequence=[frame(BEFORE) for _ in range(3)]+c+p+[frame(BEFORE),claim,claim]+[proof]*30
        source=iter(sequence)
        io=Mock(x=640,y=520)
        notes=[]
        seen=[]
        def capture():
            seen.append([c.args[0] for c in io.hold.call_args_list if c.args[0]])
            return next(source)
        hint=lambda f,k:(f is claim and k=="claim") or (owned and f is proof and k=="honey")
        with patch.object(startup.vision,"check_game",side_effect=lambda f:f), \
             patch.object(startup.pine,"hint",side_effect=hint):
            if bad_last or not owned:
                msg="После измерения" if bad_last else "не подтвердила выбор улья"
                with self.assertRaisesRegex(RuntimeError,msg):
                    startup.claim(io,{"hive":4,"speed":28,"auto_speed":True},capture,notes.append)
            else:
                self.assertEqual(startup.claim(io,{"hive":4,"speed":28,"auto_speed":True},capture,notes.append),4)
        return io,seen,notes

    def test_integration_no_route_until_two_latest_frames_claim_and_ownership_still_required(self):
        io,seen,notes=self.replay_claim()
        self.assertEqual(seen[9],["D","A"])
        self.assertNotIn("E",seen[12])
        self.assertIn("E",seen[13])  # only after two original Claim prompts
        self.assertTrue(any("один разрыв" in n for n in notes))
        self.replay_claim(owned=False)
        io,seen,_=self.replay_claim(bad_last=True)
        self.assertEqual(len(seen),10)
        self.assertEqual([c.args[0] for c in io.hold.call_args_list if c.args[0]],["D","A"])

    def test_stock_clean_success_never_invokes_split_logic_or_adds_reads(self):
        with patch("startup_split.verified_split_center") as split:
            _,seen,notes=self.replay_claim(clean=True)
        split.assert_not_called()
        self.assertEqual(len(seen),11)
        self.assertFalse(any("один разрыв" in n for n in notes))
