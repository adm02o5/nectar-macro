"""Scalar-only evidence for stock Pine terminal detours, using existing private reads."""
from collections import deque
import json
from pathlib import Path

import cv2
import numpy as np


def red_shop_geometry(frame):
    """Mirror red_shop's geometry for diagnostics, never to choose movements."""
    hsv=cv2.cvtColor(frame,cv2.COLOR_BGR2HSV)
    regions={
        "upper_wall":(400,95,830,435),
        "left_floor":(0,390,365,610),
        "right_gate":(890,80,1240,580),
        "right_wall":(975,90,1280,610),
        "sign":(490,160,650,325),
        "side_wall":(995,90,1280,365),
        "side_ledge":(1080,550,1280,840),
        "side_left_floor":(0,660,390,925),
    }
    limits={
        "upper_wall":.20, "left_floor":32/255, "right_gate":45/255,
        "right_wall":135/255, "sign":50/255, "side_wall":.55,
        "side_ledge":105/255, "side_left_floor":97/255,
    }
    bands={
        "left_floor":((16,105,135),(36,255,255)),
        "right_gate":((0,0,65),(180,38,235)),
        "right_wall":((170,120,65),(180,255,255)),
        "sign":((0,125,55),(9,255,255)),
        "side_ledge":((0,0,65),(180,50,235)),
        "side_left_floor":((16,105,135),(36,255,255)),
    }
    metrics={}
    for name,(x1,y1,x2,y2) in regions.items():
        region=hsv[y1:y2,x1:x2]
        if name in bands:
            mask=cv2.inRange(region,*bands[name])
        else:
            h,s,v=cv2.split(region)
            side=name=="side_wall"
            mask=(((h<(9 if side else 8))|(h>172))&(s>(120 if side else 130))&(v>55)).astype(np.uint8)
        fraction=float(np.count_nonzero(mask)/mask.size)
        x,y,w,h=cv2.boundingRect(mask)
        metrics[name]={
            "roi_xyxy":[x1,y1,x2,y2],
            "fraction":round(fraction,5),
            "threshold_gt":round(limits[name],5),
            "passes":fraction>limits[name],
            "mask_bbox_xywh":[x1+x,y1+y,w,h] if w else None,
        }
    yes=lambda name:metrics[name]["passes"]
    return {"rois":metrics,
            "side_path":all(yes(x) for x in ("side_wall","side_ledge","side_left_floor")),
            "front_path":yes("left_floor") and (
                (yes("upper_wall") and yes("right_gate")) or
                (yes("right_wall") and yes("sign")))}


class TerminalDetourTrace:
    """No capture or actuators; at most two three-frame decision sets per cycle."""
    PHASES=(
        ("Пешком к ульям","route_start_s"),
        ("Дерево перекрыло путь","tree_detour_s"),
        ("Подход к площадкам","row_approach_s"),
        ("Ищу площадки при отходе от стены","wall_retreat_s"),
        ("Между ульями","hive_gap_retreat_s"),
        ("Ищу ориентиры","landmark_decision_s"),
    )
    def __init__(self,source_current,clock):
        self.source_current=source_current
        self.clock=clock
        self.records=[]
        self.begin(0)

    def begin(self,cycle):
        self.cycle=cycle
        self.frames=deque(maxlen=3)
        self.phases={}
        self.decision=None
        self.pending=()

    def observe(self,frame):
        if frame.shape==(1040,1280,3):
            # vision.capture decodes a new independent array for every read.
            self.frames.append((self.clock(),frame))
        else:
            self.frames.clear()

    def note(self,msg):
        for prefix,phase in self.PHASES:
            if msg.startswith(prefix):
                t=self.clock()
                self.phases.setdefault(phase,{"first":t,"last":t})["last"]=t
                if phase=="landmark_decision_s":
                    self.decision=msg
                    self.pending=tuple(self.frames)
                return

    def select(self,shot,allow_detour):
        decision,self.decision=self.decision,None
        frames,self.pending=self.pending,()
        if (decision is None or self.cycle not in range(1,11) or len(frames)!=3
                or sum(row[0]["cycle"]==self.cycle for row in self.records)>=2):
            return
        selected=[i for i,(_,frame) in enumerate(frames,1) if frame is shot]
        if len(selected)!=1 or not self.source_current():
            return
        phases={name:{k:round(v,3) for k,v in times.items()} for name,times in self.phases.items()}
        self.records.append(({"cycle":self.cycle,"selected_frame":selected[0],
                              "allow_detour":bool(allow_detour),
                              "route_timing_s":phases,"decision":decision},frames))

    def export(self,directory):
        import pads
        import pine
        import scene
        from experiments.terminal_row_hysteresis import distant_boxes, replay
        from experiments.side_ledge_geometry import corroboration, full_frame_candidate
        data=[]
        for record,frames in self.records:
            samples=[]
            for index,(t,frame) in enumerate(frames,1):
                geometry=red_shop_geometry(frame)
                candidate=full_frame_candidate(frame,geometry["rois"]["side_left_floor"]["fraction"],
                                               geometry["rois"]["side_wall"]["fraction"])
                kind,score=scene.predict(frame)
                samples.append({"frame":index,"time_s":round(t,3),
                                "scene":kind,"scene_score":float(score),
                                "distant_boxes":distant_boxes(frame),
                                "red_shop_geometry":geometry,
                                "shifted_side_candidate":candidate,
                                "stock_red_shop":bool(pine.red_shop(frame)),
                                "hive_gap":bool(pine.hive_gap(frame)),"pad_row_y":pads.row(frame),
                                "distant_row":bool(pads.distant_row(frame))})
            candidate_samples=[{**s["shifted_side_candidate"],"elapsed_s":s["time_s"]} for s in samples]
            data.append({**record,"samples":samples,
                         "distant_row_temporal_replay":replay(samples),
                         "shifted_side_temporal_corroboration":corroboration(candidate_samples)})
        (Path(directory)/"terminal-detours.json").write_text(
            json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
