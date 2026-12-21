"""Harness-only evidence of existing navigation comparisons and holds; never steers."""
import json
from pathlib import Path
import re

import cv2


class ReturnDecisionTrace:
    """Bounded private observations at exact stock return stall decisions."""
    def __init__(self, source_current, clock, max_cycles=3):
        self.max_cycles=max(1,min(10,max_cycles))
        self.source_current=source_current
        self.clock=clock
        self.latest_pair=None
        self.pairs={}
        self.between={}
        self.active=None

    def end(self):
        self.active=None
        self.latest_pair=None

    def _timeline(self,kind,**values):
        if self.active is not None:
            events=self.between[self.active]
            if len(events)<96:
                events.append({"event":kind,"time_s":round(self.clock(),4),**values})

    def hold(self,keys,seconds):
        names=keys.replace("+"," ").split()
        if all(n in ("A","D","S","W","SPACE") for n in names):
            self._timeline("stock_hold",keys=" ".join(names),seconds=seconds)

    def compare(self, predicate, previous, current):
        result=predicate(previous,current)
        if result:
            self.latest_pair=(previous,current)
        else:
            self.latest_pair=None
        self._timeline("stock_compare",stalled=bool(result))
        return result

    def event(self, message, cycle):
        stage=None
        first=re.match(r"^Ищу выход • направление ([AD]), шаг [0-9]+/(?:20|24),",message)
        last=re.match(r"^Нет движения • проход ([AD]), шаг [0-9]+/(?:20|24), отход уже использован на ([AD]),",message)
        if first:
            stage=f"first-{first.group(1)}-retreat"
        if last:
            stage=f"final-{last.group(1)}-stop"
        key=(cycle,stage)
        if (not stage or key in self.pairs or cycle not in range(1,self.max_cycles+1)
                or self.latest_pair is None or not self.source_current()):
            return
        a,b=self.latest_pair
        if a.shape==b.shape==(1040,1280,3):
            self.pairs[key]=(message,self.clock(),a.copy(),b.copy())
            if first:
                self.between[cycle]=[]
                self.active=cycle
                self._timeline("first_recovery",direction=first.group(1))
            if last:
                self._timeline("terminal_stop",direction=last.group(1),recovery_owner=last.group(2))
                self.end()

    def export(self, output):
        # Analysis runs after the owned game is closed, on bounded verified copies.
        import pads
        import pine
        import scene
        output=Path(output)
        records=[]
        for (cycle,stage),(message,when,*frames) in sorted(self.pairs.items()):
            item={"cycle":cycle,"stage":stage,"time_s":round(when,3),"event":message,"samples":[]}
            for sample,frame in zip(("previous","decision"),frames):
                details={"name":sample}
                # Newly added directions retain only numeric terrain/guard summaries.
                # Backward-compatible A -> D archival crops are unchanged.
                legacy=stage=="first-A-retreat" or (stage=="final-D-stop" and "использован на A," in message)
                crop=frame[225:874,450:1216]
                if legacy:
                    thumb=cv2.resize(crop,(383,324),interpolation=cv2.INTER_AREA)
                    png=f"cycle-{cycle}-{stage}-{sample}.png"
                    cv2.imwrite(str(output/png),thumb)
                    details["artifact"]=png
                else:
                    h,s,v=cv2.split(cv2.cvtColor(crop,cv2.COLOR_BGR2HSV))
                    details["terrain_occupancy"]={
                        "gold":round(float(((h>=21)&(h<=38)&(s>=120)&(v>=85)).mean()),4),
                        "dark":round(float((v<65).mean()),4)}
                kind,score=scene.predict(frame)
                item["samples"].append({**details,"scene":kind,
                    "scene_score":float(score),"pad_row":pads.row(frame),
                    "distant_row":bool(pads.distant_row(frame)),"hive_gap":bool(pine.hive_gap(frame)),
                    "blue_end":bool(pine.blue_end(frame)),"right_wall":bool(pine.right_wall(frame)),
                    "owned_hint":bool(pine.hint(frame,"honey") or pine.hint(frame,"idle"))})
            records.append(item)
        (output/"return-decisions.json").write_text(json.dumps(records,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        if self.between:
            (output/"return-motion-between.json").write_text(
                json.dumps(self.between,indent=2)+"\n",encoding="utf-8")
