"""Opt-in private pre-HUD readiness metrics; no screenshot, OCR, inference or input."""
import json
from pathlib import Path

import cv2
import numpy as np


class AwaitHudTrace:
    INTERVAL_S=7.
    MAX_SAMPLES=14  # includes one reserved position for the verified HUD

    def __init__(self,clock):
        self.clock=clock
        self.source_current=lambda:False
        self.submitted=None
        self.owned=None
        self.accepted=None
        self.checked=0
        self.samples=[]
        self.last_coarse=None
        self.last_rejected=None
        self.last_observed=-float("inf")

    def launch_submitted(self):
        # A returned subprocess launch does not prove URI consumption or game join.
        self.submitted=self.clock()

    def private_owned(self,source_current):
        self.source_current=source_current
        self.owned=self.clock()

    def check(self,original,frame):
        if self.accepted is not None:
            return original(frame)
        self.checked+=1
        try:
            result=original(frame)
        except RuntimeError:
            observed=self.clock()
            try:
                self.last_rejected=(frame,observed,self.checked) if self.source_current() else None
            except TimeoutError:
                raise
            except Exception:
                self.last_rejected=None
            self._maybe_sample(frame,False,observed,self.checked)
            raise
        self.last_rejected=None
        self._maybe_sample(frame,True,self.clock(),self.checked)
        self.accepted=self.clock()
        return result

    def finish_await(self):
        # Classify the very last already-captured failure before private teardown.
        last,self.last_rejected=self.last_rejected,None
        if self.accepted is None and last is not None:
            self._maybe_sample(last[0],False,last[1],last[2],terminal=True)

    def _maybe_sample(self,frame,hud,now,index,terminal=False):
        try:
            if terminal and self.samples and self.samples[-1]["sample_number"]==index:
                self.samples[-1]["last_rejected"]=True
                return
            if not (hud or terminal) and (len(self.samples)>=self.MAX_SAMPLES-1 or
                                          now-self.last_observed<self.INTERVAL_S):
                return
            if not self.source_current():
                return
            if frame.shape!=(1040,1280,3):
                return
            gray=cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY)
            mean,sd=cv2.meanStdDev(gray)
            light,spread=float(mean[0,0]),float(sd[0,0])
            coarse=cv2.resize(gray,(16,12),interpolation=cv2.INTER_AREA)
            delta=None if self.last_coarse is None else float(cv2.absdiff(coarse,self.last_coarse).mean())
            # Uniform dark / flat / nonempty are observations, not login or loading guesses.
            stage=("verified_hud" if hud else "blank_dark" if light<=12 and spread<=3
                   else "flat_surface" if spread<=3 else "nonempty_surface")
            self.samples.append({"elapsed_s":round(now,3),"sample_number":index,
                "state":stage,"last_rejected":terminal,"luma_mean_binned":round(light/4)*4,
                "luma_spread_binned":round(spread/2)*2,
                "change_from_previous_binned":None if delta is None else round(delta/2)*2})
            self.last_coarse=coarse
            self.last_observed=now
        except TimeoutError:
            raise
        except Exception:
            # Telemetry cannot change any non-watchdog stock capture result.
            return

    def export(self,output):
        number=lambda x:round(x,3) if x is not None else None
        record={
            "stock_process_submitted_s":number(self.submitted),
            "verified_private_source_s":number(self.owned),
            "stock_hud_verified_s":number(self.accepted),
            "stock_checks_before_hud":self.checked,
            "samples":self.samples,
            "notes":"Pixel aggregates only; no OCR, auth inference, URI dispatch, or screen images.",
        }
        (Path(output)/"await-hud.json").write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
