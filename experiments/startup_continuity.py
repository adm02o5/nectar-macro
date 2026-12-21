"""Read-only experiment: does calibrated neighbor geometry explain one missing pad?

Consumes sanitized startup-trace JSON. Does not import startup or control a game.
A positive attribution is diagnostic only; it never authorizes walking or Claim.
"""
import json
from pathlib import Path
from statistics import median
import sys

import movespeed


TARGETS=(165,400,640,875,1105)
ROLES=("before-D","after-D","after-reverse-A","first-postcal-check",
       "stationary-retry-1","stationary-retry-2","stationary-retry-3")


def _x(b):
    return b[0]+b[2]/2


def _y(b):
    return b[1]+b[3]/2


def _indexed(boxes,dx=0):
    result={}
    for b in boxes:
        if len(b)!=4:
            return None
        x,y,w,h=b
        if not (90<=w<=145 and 20<=h<=34 and 385<=_y(b)<=406):
            return None
        ids=[i for i,t in enumerate(TARGETS) if abs(_x(b)-dx-t)<=25]
        if len(ids)!=1 or ids[0] in result:
            return None
        result[ids[0]]=b
    return result


def _fit(aset,bset,expect_x=0,allow_clip=False):
    dx=[_x(bset[i])-_x(aset[i]) for i in bset]
    dy=[_y(bset[i])-_y(aset[i]) for i in bset]
    if not dx:
        return False
    tolerance=3 if expect_x else 5
    if abs(median(dx)-expect_x)>2 or abs(median(dy))>(5 if expect_x else 2):
        return False
    if any(abs(d-median(dx))>tolerance for d in dx) or any(abs(d-median(dy))>1.5 for d in dy):
        return False
    for i,b in bset.items():
        a=aset[i]
        if abs(a[3]-b[3])>3:
            return False
        if abs(a[2]-b[2])<=4:
            continue
        # A single edge may shrink without moving the opposite edge.
        if not (allow_clip and 0<a[2]-b[2]<=9 and (
                abs(a[0]-b[0])<=2 or abs(a[0]+a[2]-b[0]-b[2])<=2)):
            return False
    return True


def _pitch_alias(pre,returned):
    """Do known width signatures rule out either indistinguishable one-slot shift?"""
    for shift in (-1,1):
        pairs=[(pre[i-shift],b) for i,b in returned.items() if i-shift in pre]
        if len(pairs)<2 or all(abs(a[2]-b[2])<=4 and abs(a[3]-b[3])<=3 for a,b in pairs):
            return True
    return False


def diagnose(data):
    def result(status,reason,**details):
        return {"status":status,"reason":reason,**details}
    shots=data.get("samples",())
    if tuple(row.get("phase") for row in shots)!=ROLES or data.get("postcheck_accepted"):
        return result("unproved","need_complete_failed_stock_sequence")
    if any(row.get("strict_guard_passed") is not False for row in shots[3:]):
        return result("unproved","strict_checks_not_all_misses")
    ts=[float(row["elapsed_s"]) for row in shots]
    dt=[t1-t0 for t0,t1 in zip(ts,ts[1:])]
    windows=((1.2,2.2),(1.2,2.2),(.005,.4),(.26,.75),(.26,.75),(.26,.75))
    if any(not a<=d<=b for d,(a,b) in zip(dt,windows)):
        return result("unproved","nonfresh_or_unexpected_timestamps")
    geom=[row["tight_boxes"] for row in shots]
    pre=_indexed(geom[0])
    if pre is None or not {1,2,3}.issubset(pre) or len(pre)<4:
        return result("unproved","center_and_distinct_flanks_missing_before_D")
    known_ids=sorted(pre)
    pitch=[(_x(pre[j])-_x(pre[i]))/(j-i) for i,j in zip(known_ids,known_ids[1:])]
    if not all(226<=p<=245 and abs(p-median(pitch))<=3.5 for p in pitch):
        return result("unproved","irregular_precalibration_pitch")
    d=movespeed.shift([_x(b) for b in geom[0]],[_x(b) for b in geom[1]])
    if d is None or not 45<=d<=105:
        return result("unproved","no_unambiguous_measured_D_translation")
    middle=_indexed(geom[1],dx=-d)
    if middle is None or set(middle)!=set(pre) or not _fit(pre,middle,-d):
        return result("unproved","D_lost_or_replaced_a_reference")
    on_return=[_indexed(boxes) for boxes in geom[2:]]
    needed=set(pre)-{2}
    if any(row is None or set(row)!=needed for row in on_return):
        return result("unproved","other_neighbor_missing_extra_or_misaligned")
    if not all(_fit(pre,row,allow_clip=i>0) for i,row in enumerate(on_return)):
        return result("unproved","neighbor_shape_or_camera_pose_changed")
    if _pitch_alias(pre,on_return[0]):
        return result("unproved","one_hive_pitch_alias_not_excluded_by_widths")
    speed=movespeed.estimate(*[[_x(box) for box in row] for row in geom[:3]])
    reported=data.get("measured_speed")
    if speed is None or not isinstance(reported,(float,int)) or abs(speed-reported)>.1:
        return result("unproved","calibration_motion_not_independently_reproduced")
    return result("center_only_absence","same_neighbors_after_bounded_D_then_A",
                  matched_neighbor_ids=sorted(needed),pitch_px=round(median(pitch),2),
                  d_shift_px=float(d),estimated_speed=speed,
                  stationary_samples=len(on_return)-1, action_authorized=False)


if __name__=="__main__":
    if len(sys.argv)!=2:
        sys.exit("usage: python -B -m experiments.startup_continuity startup-trace.json")
    print(json.dumps(diagnose(json.loads(Path(sys.argv[1]).read_text())),indent=2))
