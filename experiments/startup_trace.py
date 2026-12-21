"""Experimental trace of exact startup frames already consumed by the stock guard."""
import json
from pathlib import Path
from statistics import median
import time

import cv2
import numpy as np


def _boxes(bgr,lo,hi,width,height):
    binary=cv2.inRange(bgr[lo:hi],(210,)*3,(255,)*3)
    contours=cv2.findContours(binary,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]
    boxes=[]
    for contour in contours:
        x,y,w,h=cv2.boundingRect(contour)
        if width[0]<=w<=width[1] and height[0]<=h<=height[1]:
            boxes.append((x,y+lo,w,h))
    return sorted(boxes)


def geometry(bgr):
    """Pad geometry clues, not pad/pose/zoom authority."""
    tight=_boxes(bgr,376,427,(80,165),(15,42))
    broader=_boxes(bgr,265,540,(64,240),(9,65))
    rows=[]
    for anchor in broader:
        anchor_y=anchor[1]+anchor[3]/2
        group=[box for box in broader if abs(box[1]+box[3]/2-anchor_y)<=16]
        if len(group)<3:
            continue
        xs=sorted(b[0]+b[2]/2 for b in group)
        spans=[z-x for x,z in zip(xs,xs[1:]) if 140<=z-x<=315]
        if len(spans)<2:
            continue
        rows.append((len(spans),len(group),abs(anchor_y-401),group,spans))
    selected=max(rows,key=lambda x:(x[0],x[1],-x[2]),default=None)
    clue=None
    if selected is not None:
        group,spans=selected[3:]
        centers=[(x+w/2,y+h/2) for x,y,w,h in group]
        xs=[x for x,_ in centers];ys=[y for _,y in centers]
        slope=None
        if max(xs)-min(xs)>10:
            slope=round(float(np.polyfit(xs,ys,1)[0]),5)
        clue={"candidate_count":len(group),"median_y":float(median(ys)),
              "median_box_width":float(median(b[2] for b in group)),
              "median_spacing":float(median(spans)),"row_slope":slope}
    return {"tight_boxes":tight,"wide_boxes":broader,
            "wide_row_clue":clue}


def diagram(values):
    # Only candidate rectangles on a blank coordinate grid, never game/HUD pixels.
    canvas=np.zeros((290,640,3),dtype=np.uint8)
    for y in (376,427):
        cv2.line(canvas,(0,y-250),(639,y-250),(115,115,115),1)
    for x,y,w,h in values["wide_boxes"]:
        cv2.rectangle(canvas,(x//2,y-250),((x+w)//2,y+h-250),(53,140,230),1)
    for x,y,w,h in values["tight_boxes"]:
        cv2.rectangle(canvas,(x//2,y-250),((x+w)//2,y+h-250),(95,223,120),2)
    return canvas


class StartupTrace:
    cal_roles=("before-D","after-D","after-reverse-A")
    post_roles=("first-postcal-check","stationary-retry-1",
                "stationary-retry-2","stationary-retry-3")

    def __init__(self,source_current,clock=time.monotonic,center_tiles=False):
        self.source_current=source_current
        self.clock=clock
        self.center_tiles=center_tiles
        self.frames=[]
        self.calibrated=False
        self.post_checks=0
        self.accepted=False
        self.started=False
        self.estimated_speed=None

    def _keep(self,role,frame,passed=None):
        if len(self.frames)>=7:
            return
        try:
            if self.source_current() and frame.shape==(1040,1280,3):
                self.frames.append((role,self.clock(),passed,frame.copy()))
        except TimeoutError:
            raise
        except Exception:
            pass

    def calibrate(self,original,io,shot):
        if self.started:
            return original(io,shot)
        self.started=True
        index=0
        def observe():
            nonlocal index
            image=shot()
            if index<len(self.cal_roles):
                self._keep(self.cal_roles[index],image)
            index+=1
            return image
        result=original(io,observe)
        self.estimated_speed=result
        self.calibrated=True
        return result

    def spawn(self,original,frame):
        outcome=original(frame)
        if self.calibrated and not self.accepted and self.post_checks<len(self.post_roles):
            self._keep(self.post_roles[self.post_checks],frame,bool(outcome))
            self.post_checks+=1
            self.accepted=bool(outcome)
        return outcome

    def export(self,output):
        from movespeed import plates
        root=Path(output)
        observations=[]
        center_inputs=[]
        for index,(phase,elapsed,passed,bgr) in enumerate(self.frames,1):
            values=geometry(bgr)
            if self.center_tiles:
                center_inputs.append((phase,elapsed,passed,bgr,values["tight_boxes"]))
            file=f"startup-{index:02d}-{phase}.png"
            cv2.imwrite(str(root/file),diagram(values))
            observations.append({"phase":phase,"elapsed_s":round(elapsed,3),
                                 "strict_guard_passed":passed,
                                 "strict_centers":plates(bgr),"geometry_diagram":file,
                                 **values})
        data={"measured_speed":self.estimated_speed,"postcheck_accepted":self.accepted,
              "samples":observations}
        (root/"startup-trace.json").write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
        if self.center_tiles and center_inputs:
            from experiments.startup_center_tiles import export_center
            export_center(root,center_inputs)
