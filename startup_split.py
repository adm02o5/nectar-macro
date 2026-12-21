"""Strict calibration-local proof for the observed one-column split start pad."""
from statistics import median

import cv2
import numpy as np

import movespeed


Y0=376
def _xc(box):
    return box[0]+box[2]/2


def _yc(box):
    return box[1]+box[3]/2


def _mask(frame):
    return cv2.inRange(frame[Y0:427],(210,)*3,(255,)*3)


def _whole(mask):
    return [(x,y+Y0,w,h) for x,y,w,h in
            (cv2.boundingRect(c) for c in cv2.findContours(
                mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0])
            if 80<=w<=165 and 15<=h<=42]


def _one(boxes,x,x_tol):
    hits=[b for b in boxes if abs(_xc(b)-x)<=x_tol]
    return hits[0] if len(hits)==1 else None


def _matching_size(a,b):
    return abs(a[2]-b[2])<=4 and abs(a[3]-b[3])<=3


def _split(mask,reference,cx,cy):
    # Only bright components within the confirmed center's expected local box.
    _,labels,stats,_=cv2.connectedComponentsWithStats(mask,connectivity=8)
    plausible=[]
    for i,(x,y,w,h,area) in enumerate(stats[1:],1):
        b=(int(x),int(y)+Y0,int(w),int(h))
        if (24<=w<=79 and 15<=h<=42 and abs(_xc(b)-cx)<=reference[2]/2+4
                and abs(_yc(b)-cy)<=3 and area>=.57*w*h):
            plausible.append((b,i))
    if len(plausible)!=2:
        return None
    (left,lid),(right,rid)=sorted(plausible)
    lx,ly,lw,lh=left
    rx,ry,rw,rh=right
    if rx-lx-lw!=1 or abs(ly-ry)>1 or abs(ly+lh-ry-rh)>1:
        return None
    top=max(ly,ry)
    bottom=min(ly+lh,ry+rh)
    height=max(ly+lh,ry+rh)-min(ly,ry)
    width=rx+rw-lx
    if not (80<=width<=165 and 15<=height<=42 and
            abs(width-reference[2])<=4 and abs(height-reference[3])<=2 and
            abs(lx+width/2-cx)<=3 and abs(min(ly,ry)+height/2-cy)<=2):
        return None
    # Require facing bright edges over the same substantial vertical run;
    # merely adjacent bounding boxes or disconnected specks are insufficient.
    edge_labels=labels[top-Y0:bottom-Y0]
    if np.count_nonzero((edge_labels[:,rx-2]==lid)&(edge_labels[:,rx]==rid))<.40*(bottom-top):
        return None
    return left,right


def verified_split_center(calibration,post,measured):
    """No frames/caps synthesized. Require measured D/A and repeat current pose."""
    if (len(calibration)!=3 or len(post)!=4 or measured is None or
            not 14<=measured<=60):
        return False
    frames=[*calibration,*post]
    if len({id(f) for f in frames})!=7 or any(f.shape!=(1040,1280,3) for f in frames):
        return False
    before,displaced,returned=map(_mask,calibration)
    initial=_whole(before)
    refs=[_one(initial,x,24) for x in (400,640,875)]
    if any(b is None for b in refs):
        return False
    left,center,right=refs
    # First establish both known flank spacings and a bright center with a
    # width distinct from either flank; a repeated one-hive shift is ambiguous.
    spans=[_xc(b)-_xc(a) for a,b in zip(refs,refs[1:])]
    if not (all(226<=d<=245 for d in spans) and abs(spans[0]-spans[1])<=4 and
            all(abs(_yc(b)-_yc(center))<=2 for b in (left,right)) and
            all(abs(b[2]-center[2])>4 for b in (left,right))):
        return False
    middle=_whole(displaced)
    d=movespeed.shift([_xc(b) for b in initial],[_xc(b) for b in middle])
    if d is None or not 50<=d<=90:
        return False
    m=[_one(middle,_xc(b)-d,3) for b in refs]
    if any(b is None for b in m) or not all(_matching_size(a,b) for a,b in zip(refs,m)):
        return False
    dy=[_yc(b)-_yc(a) for a,b in zip(refs,m)]
    if abs(median(dy))>5 or max(abs(y-median(dy)) for y in dy)>1.5:
        return False
    # The unchanged estimator independently verifies return movement using
    # stock whole plates. The new center proof must not supply that estimate.
    old_estimate=movespeed.estimate(*[sorted(_xc(b) for b in boxes)
                                     for boxes in (initial,middle,_whole(returned))])
    if old_estimate!=measured:
        return False
    proof=[]
    for mask in (returned,_mask(post[-2]),_mask(post[-1])):
        whole=_whole(mask)
        neighbors=[_one(whole,_xc(b),6) for b in (left,right)]
        if any(b is None for b in neighbors) or not all(
                _matching_size(a,b) for a,b in zip((left,right),neighbors)):
            return False
        shifts=[(_xc(b)-_xc(a),_yc(b)-_yc(a)) for a,b in zip((left,right),neighbors)]
        dxs,dys=zip(*shifts)
        if abs(dxs[0]-dxs[1])>3 or max(map(abs,dys))>2 or abs(dys[0]-dys[1])>1:
            return False
        center_pair=_split(mask,center,_xc(center)+median(dxs),_yc(center)+median(dys))
        if center_pair is None:
            return False
        proof.append(center_pair)
    # Insist on the same particular split in the current two fresh reads,
    # consistent as well with the original post-A observation.
    return all(abs(a-b)<=2 for past,new in zip(proof,proof[1:])
               for old_box,new_box in zip(past,new) for a,b in zip(old_box,new_box))
