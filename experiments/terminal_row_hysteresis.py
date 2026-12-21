"""Score-only replay of distant-row continuity. Never drives camera, movement or claims."""
import cv2
import numpy as np


def distant_boxes(frame):
    """Geometry of the same stock distant pad mask, no screen pixels exported."""
    if frame.shape!=(1040,1280,3):
        return []
    hsv=cv2.cvtColor(frame[180:500],cv2.COLOR_BGR2HSV)
    white=cv2.inRange(hsv,(0,0,208),(179,50,255))
    rim=cv2.inRange(hsv,(16,82,125),(37,255,255))
    rim |= cv2.inRange(hsv,(105,130,100),(130,255,255))
    found=[]
    for contour in cv2.findContours(white,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]:
        x,y,w,h=cv2.boundingRect(contour)
        if not (90<=w<=400 and 6<=h<=46 and w>=5*h and y+h<300):
            continue
        r=float(rim[y+h:y+h+18,x:x+w].mean())
        if r>=75:
            found.append((x,y+180,w,h,round(r,1)))
    return sorted(found)


def _pairs(obs):
    if not obs["distant_row"]:
        return []
    boxes=obs.get("distant_boxes",[])
    return [(a,b) for i,a in enumerate(boxes) for b in boxes[i+1:]
            if abs(a[1]-b[1])<28 and b[0]-a[0]>180]


def _same_pair(a,b):
    # Both separately identified contour x/y/size signatures must persist.
    loops=lambda pair:pair[1][0]-pair[0][0]
    return abs(loops(a)-loops(b))<=14 and all(
        abs(x[0]-y[0])<=12 and abs(x[1]-y[1])<=9 and
        abs(x[2]-y[2])<=15 and abs(x[3]-y[3])<=6 for x,y in zip(a,b))


def replay(observations):
    """Review at most 3 normal + 2 hypothetical stationary reads; require latest match."""
    if not observations or len(observations)>5:
        return {"status":"invalid_observation_count","action_authorized":False}
    previous=None
    status={"status":"insufficient_current_pair","action_authorized":False}
    last_time=None
    last_index=None
    for sample in observations:
        t=sample["time_s"]
        index=sample["frame"]
        if (last_time is not None and t<=last_time) or (last_index is not None and index<=last_index):
            return {"status":"nonfresh_observation","action_authorized":False}
        last_time=t
        last_index=index
        if sample["scene"]=="road" and sample["scene_score"]>.85:
            previous=None
            status={"status":"road_veto","action_authorized":False}
            continue
        pairs=_pairs(sample)
        matches=[]
        if previous and .18<=t-previous[0]<=.75:
            matches=[(a,b) for a in previous[2] for b in pairs if _same_pair(a,b)]
        if len(matches)==1:
            status={"status":"stable_latest_distant_pair","action_authorized":False,
                    "frame_indices":[previous[1],index],"last_pair_xywh_rim":matches[0][1]}
        else:
            status={"status":"insufficient_current_pair","action_authorized":False}
        previous=(t,index,pairs) if pairs else None
    return status
