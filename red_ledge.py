"""Confirm the red HQ corner when the grey ledge is left of the usual gate."""
import cv2
import numpy as np


def ledge_boundary(crop):
    # This exact game strip is also the historical cN-return crop, downsampled
    # from [355:872,460:1216]. No player text or HUD is necessary for the score.
    if crop.shape!=(258,378,3):
        return {"matches":False,"rows":0}
    h,s,v=cv2.split(cv2.cvtColor(crop,cv2.COLOR_BGR2HSV))
    red=((h<9)|(h>170))&(s>120)&(v>55)
    gray=(s<=50)&(v>=65)&(v<=235)
    observed=[]
    for y in range(48,240):
        if not red[y,-16:].all():
            continue
        nonred=np.flatnonzero(~red[y])
        x=int(nonred[-1])+1 if len(nonred) else 0
        if not 180<=x<=280:
            continue
        near=np.flatnonzero(gray[y,x-10:x+1])
        if not len(near):
            continue
        edge=x-10+int(near[-1])
        leftbreak=np.flatnonzero(~gray[y,:edge])
        run=edge-int(leftbreak[-1]) if len(leftbreak) else edge
        if run>=22:
            observed.append((y,x,run))
    if len(observed)<3:
        return {"matches":False,"rows":len(observed)}
    a=np.asarray(observed)
    slope,offset=np.polyfit(a[:,0],a[:,1],1)
    rms=float(np.sqrt(np.mean((a[:,1]-np.polyval((slope,offset),a[:,0]))**2)))
    center=float(100*slope+offset)
    height=int(a[-1,0]-a[0,0]+1)
    max_gap=int(np.diff(a[:,0]).max())
    median_run=float(np.median(a[:,2]))
    matches=(len(observed)>=90 and height>=95 and max_gap<=9 and median_run>=44 and
             -.24<=slope<=-.13 and rms<=1.6 and 228<=center<=254)
    return {"matches":bool(matches),"rows":len(observed),"span_rows":height,"max_row_gap":max_gap,
            "gray_run_median_px_halfscale":median_run,"border_x_at_y100":round(center,3),
            "border_slope":round(float(slope),4),"fit_rms_px_halfscale":round(rms,3)}


def full_frame_candidate(frame,floor_fraction,wall_fraction):
    if frame.shape!=(1040,1280,3) or floor_fraction<.65 or wall_fraction<.80:
        return {"eligible":False,"matches":False}
    crop=cv2.resize(frame[355:872,460:1216],(378,258),interpolation=cv2.INTER_AREA)
    return {"eligible":True,**ledge_boundary(crop)}


def shifted_edge(frame):
    if frame.shape!=(1040,1280,3):
        return None
    floor=cv2.cvtColor(frame[660:925,:390],cv2.COLOR_BGR2HSV)
    gold=cv2.inRange(floor,(16,105,135),(36,255,255))
    if gold.mean()<.65*255:
        return None
    h,s,v=cv2.split(cv2.cvtColor(frame[90:365,995:],cv2.COLOR_BGR2HSV))
    red=((h<9)|(h>170))&(s>120)&(v>55)
    match=full_frame_candidate(frame,gold.mean()/255,red.mean())
    return match if match["matches"] else None


def confirmed_side(samples):
    """Require two consistent views, including the final stationary frame."""
    if len(samples)!=3:
        return False
    newest=shifted_edge(samples[-1])
    if not newest:
        return False
    for other in samples[:-1]:
        if other is samples[-1] or np.shares_memory(other,samples[-1]):
            continue
        old=shifted_edge(other)
        if (old and abs(old["border_slope"]-newest["border_slope"])<=.035
                and abs(old["border_x_at_y100"]-newest["border_x_at_y100"])<=14):
            return True
    return False
