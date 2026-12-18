import json
import tempfile
import unittest
from unittest.mock import Mock,patch
import numpy as np
from plans import ROOT,defaults,validate,Schedule,parse,Path,cv2
from tasks.routes import gather, movement


class Plans(unittest.TestCase):
    def setUp(self):
        self.cfg=json.loads((ROOT/"config.default.json").read_text())
        self.plan=defaults(self.cfg)

    def test_order_and_missing(self):
        self.plan["Pepper Patch"].update(enabled=True,order=1,route=[])
        self.plan["Pine Tree Forest"]["order"]=2
        with self.assertRaises(ValueError):
            validate(self.plan)
        self.plan["Pepper Patch"]["route"]=parse("W+D 1.2\n@SPACE 0.1")
        self.assertEqual(validate(self.plan),["Pepper Patch","Pine Tree Forest"])
        with self.assertRaises(ValueError):
            parse("F3 2")

    def test_cooldown(self):
        with tempfile.TemporaryDirectory() as d:
            clock=Path(d)/"timer.json"
            self.plan["Spider"].update(enabled=True,interrupt=True,delay=1)
            with patch("plans.time.time",return_value=1000000) as now:
                sched=Schedule(self.plan,clock)
                self.assertEqual(sched.scan(None),[])
                now.return_value+=65
                self.assertEqual(sched.scan(None,True),["Spider"])
                sched.finish("Spider")
                again=Schedule(self.plan,clock)
                now.return_value+=100
                self.assertFalse(again.scan(None))

    def test_template(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"pic.png"
            pic=np.zeros((20,20,3),np.uint8)
            pic[2:10]=255
            cv2.imwrite(str(path),pic)
            self.plan["Sprout"].update(enabled=True,image=str(path))
            sched=Schedule(self.plan,Path(d)/"time.json")
            self.assertFalse(sched.scan(lambda:np.zeros_like(pic)))
            self.assertEqual(sched.scan(lambda:pic),["Sprout"])

    def test_mirror_interrupt(self):
        io=Mock()
        self.cfg.update(step=.5,width=2,mirror=True,speed=28,base_speed=28)
        movement(io,self.cfg,"A")
        io.hold.assert_called_once_with("D",1,click=True)
        self.assertEqual(gather(io,self.cfg,lambda:0,lambda:True),"Задача в очереди")

    def test_trace(self):
        from recorder import Trace
        t=Trace()
        for key,state,sec in [("W",True,1),("W",True,1.1),("D",True,1.5),
                              ("D",False,2),("W",False,2.4),("E",True,3),("E",False,3.2)]:
            t.change(key,state,sec)
        self.assertEqual(parse("\n".join(t.steps)),[["@W",.5],["@D+W",.5],["@W",.4],["@",.6],["@E",.2]])
