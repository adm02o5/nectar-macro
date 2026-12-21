"""Privacy-reduced center-pad evidence from already-retained startup frames."""
from pathlib import Path
from statistics import median
import json

import cv2
import numpy as np


WIDTH,HEIGHT=160,48
COLS,ROWS=10,4
PALETTE=np.array([(37,31,34),(95,87,87),(180,164,138),(224,224,224),(79,132,222)],np.uint8)
PHASES=("before-D","after-reverse-A","first-postcal-check","stationary-retry-1",
        "stationary-retry-2","stationary-retry-3")


def center(box):
    x,y,w,h=box
    return x+w/2,y+h/2


def anchor(boxes):
    # Require one visible center and known flanks before motion; never infer across
    # a missing initial anchor or select an unrecognized arbitrary point on screen.
    middles=[b for b in boxes if abs(center(b)[0]-640)<=25]
    if len(middles)!=1:
        return None
    x,y=center(middles[0])
    neighbors=[b for b in boxes if 210<=abs(center(b)[0]-x)<=490 and abs(center(b)[1]-y)<=5]
    if not (any(center(b)[0]<x for b in neighbors) and any(center(b)[0]>x for b in neighbors)):
        return None
    return (x,y),neighbors


def predicted_center(reference,boxes):
    (x,y),flanks=reference
    pairs=[]
    for old in flanks:
        a,b=center(old)
        candidates=[new for new in boxes if abs(center(new)[0]-a)<=9 and
                    abs(center(new)[1]-b)<=4 and abs(new[2]-old[2])<=12 and abs(new[3]-old[3])<=3]
        if len(candidates)==1:
            p,q=center(candidates[0])
            pairs.append((a,p-a,q-b))
    if len(pairs)<2 or not (min(t[0] for t in pairs)<x<max(t[0] for t in pairs)):
        return None
    dx=median(t[1] for t in pairs)
    dy=median(t[2] for t in pairs)
    if any(abs(a-dx)>4 or abs(b-dy)>2 for _,a,b in pairs):
        return None
    return x+dx,y+dy


def _longest_row_run(mask):
    longest=0
    for row in mask:
        edges=np.flatnonzero(np.diff(np.r_[False,row,False]))
        if len(edges):
            longest=max(longest,int(max(edges[1::2]-edges[::2])))
    return longest


def _measure(mask):
    count,_,stats,_=cv2.connectedComponentsWithStats(mask.astype(np.uint8),connectivity=8)
    boxes=[v.tolist() for v in stats[1:count] if v[2]>=16 and v[3]>=5 and v[4]>=70]
    boxes=sorted(boxes,key=lambda b:b[4],reverse=True)[:3]
    return {"coverage":round(float(mask.mean()),5),"longest_row_run_px":_longest_row_run(mask),
            "components_roi_xywh_area":boxes}


def summarize(frame,xy):
    if frame.shape!=(1040,1280,3):
        return None
    x,y=map(round,xy)
    x1,y1,x2,y2=x-WIDTH//2,y-HEIGHT//2,x+WIDTH//2,y+HEIGHT//2
    # Even on malformed inputs, the crop stays within this pad's backdrop band.
    if not (530<=x1<x2<=750 and 360<=y1<y2<=435):
        return None
    roi=frame[y1:y2,x1:x2]
    intensity=roi.min(axis=2)
    chroma=roi.max(axis=2)-intensity
    neutral=chroma<=36
    high=intensity>=210
    keys={"stock_210":high,"neutral_165":(intensity>=165)&neutral,
          "neutral_185":(intensity>=185)&neutral,
          "neutral_200":(intensity>=200)&neutral,"neutral_225":(intensity>=225)&neutral}
    coarse=np.empty((ROWS,COLS,3),np.uint8)
    for ri,top in enumerate(range(0,HEIGHT,HEIGHT//ROWS)):
        for ci,left in enumerate(range(0,WIDTH,WIDTH//COLS)):
            tile=np.s_[top:top+HEIGHT//ROWS,left:left+WIDTH//COLS]
            # Forty categorical tiles only. No raw colors, text mask or glyph-scale pixels.
            kind=(3 if high[tile].mean()>=.42 else 2 if keys["neutral_165"][tile].mean()>=.38
                  else 4 if (chroma[tile]>52).mean()>=.38
                  else 0 if (intensity[tile]<65).mean()>=.60 else 1)
            coarse[ri,ci]=PALETTE[kind]
    return coarse,{"source_roi_xyxy":[x1,y1,x2,y2],
                   "grid_cols_rows":[COLS,ROWS],
                   "masks":{name:_measure(mask) for name,mask in keys.items()}}


def export_center(directory,frames):
    """The inputs are exact existing private frames plus their geometry, never new reads."""
    root=Path(directory)
    by_role={role:(when,passed,frame,boxes) for role,when,passed,frame,boxes in frames
             if role in PHASES}
    baseline=by_role.get("before-D")
    reference=anchor(baseline[3]) if baseline is not None else None
    data={"scope":"160x48 game backdrop, 10x4 categorical tiles, no original pixels",
          "samples":[],"omitted":{},"decision_unchanged":True}
    for role in PHASES:
        if role not in by_role:
            continue
        when,passed,frame,boxes=by_role[role]
        xy=(reference[0] if role=="before-D" else predicted_center(reference,boxes)) if reference else None
        summary=summarize(frame,xy) if xy is not None else None
        if summary is None:
            data["omitted"][role]="unverified_center_reference_or_crop_out_of_bounds"
            continue
        tiles,metrics=summary
        name=f"center-pad-{role}-tiles.png"
        # Magnify the forty tiles for readability; no new image information is added.
        if cv2.imwrite(str(root/name),cv2.resize(tiles,(80,32),interpolation=cv2.INTER_NEAREST)):
            metrics["tile_artifact"]=name
        data["samples"].append({"phase":role,"elapsed_s":round(when,3),
                                "stock_guard_passed":passed,**metrics})
    (root/"center-pad-metrics.json").write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
