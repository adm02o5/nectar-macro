"""No-motion side effects from the diagnostic for the observed D8 -> D18 stop."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,call,patch

import numpy as np

import pine
from experiments.return_decision_trace import ReturnDecisionTrace


class RightStallTraceTests(unittest.TestCase):
    def replay(self,enabled):
        cfg={"base_speed":28,"speed":28.6,"return_to_hive":pine.BACK}
        io=Mock()
        outcomes=[]
        source=[]
        for idx in range(1,39):
            f=np.zeros((1040,1280,3),np.uint8)
            f[0,0,0]=idx
            source.append(f)
        read=Mock(side_effect=source)
        trace=ReturnDecisionTrace(lambda:True,lambda:10.) if enabled else None

        def stalled(_previous,current):
            # D7/D8 followed by D17/D18, with non-still comparisons in between.
            return int(current[0,0,0]) in {27,28,37,38}

        def log(msg):
            outcomes.append(msg)
            if trace:
                trace.event(msg,3)

        def measured_hold(names,seconds):
            io.hold(names,seconds)
            if trace:
                trace.hold(names,seconds)

        wrapper=Mock(hold=measured_hold)
        with patch.object(pine,"hint",return_value=False),patch.object(pine,"hive_gap",return_value=False), \
             patch.object(pine,"meadow",return_value=False),patch.object(pine,"leaderboard",return_value=False), \
             patch.object(pine,"near_fence",return_value=False),patch.object(pine,"blue_end",return_value=False), \
             patch("pads.row",return_value=None), \
             patch.object(pine,"stalled",side_effect=(lambda a,b:trace.compare(stalled,a,b)) if trace else stalled):
            with self.assertRaisesRegex(RuntimeError,"Остановка без Reset"):
                pine.search(wrapper,cfg,read,log)
        return trace,read.call_count,io.hold.call_args_list,outcomes

    def test_d_to_d_pair_and_intervening_stock_holds_are_observation_only(self):
        trace,hits,commands,events=self.replay(True)
        _,hits0,commands0,events0=self.replay(False)
        self.assertEqual((hits,commands,events),(hits0,commands0,events0))
        self.assertTrue(any("направление D, шаг 8/24" in log for log in events))
        self.assertTrue(any("проход D, шаг 18/24" in log for log in events))
        self.assertEqual([(c.args[0],c.args[1]) for c in commands if "SPACE" in c.args[0]], [("D SPACE",.15)])
        self.assertEqual(commands.count(call("S",.32)),1)
        self.assertFalse(any(set(c.args[0].split()) & {"E","R","ESC","ENTER"} for c in commands))
        self.assertEqual(sorted(trace.pairs),[(3,"final-D-stop"),(3,"first-D-retreat")])
        groups=trace.between[3]
        self.assertEqual(groups[0]["event"],"first_recovery")
        self.assertEqual(groups[-1]["event"],"terminal_stop")
        self.assertEqual(groups[-1]["recovery_owner"],"D")
        self.assertTrue(any(row.get("stalled") is False for row in groups))
        self.assertEqual([(r["keys"],r["seconds"]) for r in groups if r["event"]=="stock_hold"][:2],
                         [("S",.32),("D SPACE",.15)])
        self.assertIsNone(trace.active)
        with tempfile.TemporaryDirectory() as d, patch("scene.predict",return_value=("hive",.7)):
            trace.export(d)
            files={p.name for p in Path(d).iterdir()}
            self.assertEqual(files,{"return-decisions.json","return-motion-between.json"})
            data=json.loads((Path(d)/"return-decisions.json").read_text())
            self.assertTrue(all("terrain_occupancy" in r and "artifact" not in r
                                for f in data for r in f["samples"]))

    def test_rejected_scope_and_unapproved_controls_cannot_be_logged(self):
        f=np.zeros((1040,1280,3),np.uint8)
        trace=ReturnDecisionTrace(lambda:False,lambda:0.)
        trace.compare(lambda a,b:True,f,f)
        trace.event("Ищу выход • направление D, шаг 8/24, площадка None",3)
        trace.hold("D SPACE",.15)
        self.assertEqual(trace.pairs,{})
        self.assertEqual(trace.between,{})
        trace=ReturnDecisionTrace(lambda:True,lambda:0.)
        trace.compare(lambda a,b:True,f,f)
        trace.event("Ищу выход • направление D, шаг 8/24, площадка None",3)
        trace.hold("E",.12)
        for _ in range(110):trace.hold("D",.36)
        self.assertEqual(len(trace.between[3]),96)
        self.assertFalse(any(r.get("keys")=="E" for r in trace.between[3]))
