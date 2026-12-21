"""Exact retained geometry replay plus safety negatives for the offline evaluator."""
from copy import deepcopy
import unittest

from experiments.startup_continuity import ROLES, diagnose


def trace():
    a=[[338,382,126,28],[576,382,120,28],[809,382,125,28],[1038,382,138,28]]
    d=[[268,379,128,28],[508,379,120,28],[742,379,123,28],[972,379,134,28]]
    r=[[339,382,125,28],[810,382,125,28],[1038,382,139,28]]
    f=[[347,382,117,28],*r[1:]]
    frames=[a,d,r,r,r,r,f]
    times=(17.028,18.420,19.821,19.853,20.181,20.505,20.834)
    return {"measured_speed":28.3,"postcheck_accepted":False,"samples":[
        {"phase":role,"strict_guard_passed":None if i<3 else False,
         "elapsed_s":times[i],"tight_boxes":deepcopy(frames[i])} for i,role in enumerate(ROLES)]}


class StartupContinuityTests(unittest.TestCase):
    def test_exact_failed_live_geometry_is_attributed_without_actions(self):
        result=diagnose(trace())
        self.assertEqual(result["status"],"center_only_absence")
        self.assertEqual(result["matched_neighbor_ids"],[1,3,4])
        self.assertAlmostEqual(result["pitch_px"],235.5)
        self.assertEqual(result["stationary_samples"],4)
        self.assertIs(result["action_authorized"],False)

    def test_extra_lost_neighbor_or_a_new_candidate_rejects(self):
        for edit in (-1,1):
            with self.subTest(edit=edit):
                data=trace()
                boxes=data["samples"][4]["tight_boxes"]
                if edit==-1:boxes.pop()
                else:boxes.append([102,382,126,28])
                self.assertEqual(diagnose(data)["reason"],"other_neighbor_missing_extra_or_misaligned")

    def test_vertical_or_horizontal_drift_cannot_become_a_valid_recovery(self):
        for ix,offset in ((0,11),(1,5)):
            with self.subTest(ix=ix):
                data=trace()
                for box in data["samples"][4]["tight_boxes"]:box[ix]+=offset
                self.assertEqual(diagnose(data)["status"],"unproved")

    def test_one_pitch_alias_rejects_even_if_centers_and_motion_appear_valid(self):
        data=trace()
        for row in data["samples"]:
            for b in row["tight_boxes"]:
                center=b[0]+b[2]/2
                b[2]=124
                b[0]=center-62
        self.assertEqual(diagnose(data)["reason"],"one_hive_pitch_alias_not_excluded_by_widths")

    def test_stale_capture_and_repeated_pose_during_D_are_rejected(self):
        data=trace()
        data["samples"][4]["elapsed_s"]=data["samples"][3]["elapsed_s"]
        self.assertEqual(diagnose(data)["reason"],"nonfresh_or_unexpected_timestamps")
        data=trace()
        data["samples"][1]["tight_boxes"]=deepcopy(data["samples"][0]["tight_boxes"])
        self.assertEqual(diagnose(data)["reason"],"no_unambiguous_measured_D_translation")

    def test_neighbor_from_wrong_row_or_restore_not_confirmed(self):
        data=trace()
        data["samples"][5]["tight_boxes"][0][2]=143
        self.assertEqual(diagnose(data)["reason"],"neighbor_shape_or_camera_pose_changed")
        data=trace()
        data["postcheck_accepted"]=True
        self.assertEqual(diagnose(data)["status"],"unproved")
