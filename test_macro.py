import unittest
from unittest.mock import Mock
import json
import numpy as np
from main import ROOT, convert, gather, vision, route


class TestMacro(unittest.TestCase):
    def test_cycle(self):
        cfg = json.loads((ROOT / "config.default.json").read_text())
        cfg.update(bar=[0, 0, 100, 8], prompt=[0, 10, 100, 30],
                   speed=56, base_speed=28, pattern="Squares", full=1,
                   filled=[[[35,80,80],[90,255,255]]],
                   empty=[[[0,0,20],[179,55,160]]])
        io = Mock()
        route(io, cfg, [["W", 2], ["@E", .1]])
        self.assertEqual(io.hold.call_args_list[0].args, ("W", 1))
        io.hold.assert_called_with("E", .1)
        shot = np.full((40, 100, 3), 60, np.uint8)
        shot[12:16, 5:15] = 255
        honey = shot[10:20, :20].copy()
        def frame(n):
            result = shot.copy()
            result[:8, :n] = (0, 255, 0)
            return result
        self.assertEqual(vision.fill(frame(35), cfg), .35)
        with self.assertRaises(ValueError):
            vision.fill(np.zeros_like(shot), cfg)
        levels = iter([0, .5, 1, 1])
        gather(io, cfg, lambda: next(levels))
        frames = iter(map(frame, [100, 50, 0, 0, 0]))
        convert(io, cfg, lambda: next(frames), honey)
        io.hold.assert_any_call("E", .12)

    def test_repeat_after_conversion(self):
        import main, plans
        from unittest.mock import patch
        from contextlib import ExitStack
        cfg=json.loads((ROOT/"config.default.json").read_text())
        cfg.update(plan=plans.defaults(cfg),once=True,quest_mode=False)
        with ExitStack() as stack:
            def stub(name,**kw):
                return stack.enter_context(patch("main."+name,**kw))
            stub("vision.capture")
            stub("vision.check_game")
            stub("vision.read_or_pause",return_value=(None,0))
            # Initial check, gauge, three fresh checks before each Reset.
            stub("pine.empty",side_effect=[True]*5+[False]+[True]*5)
            stub("pine.at_hive",return_value=True)
            stub("route")
            stub("navigation.pickup",return_value=True)
            stub("gather",return_value="Порог заполнения")
            stub("Schedule").return_value.scan.return_value=[]
            convert=stub("convert")
            depart=stub("navigation.depart",side_effect=[None,SystemExit])
            with self.assertRaises(SystemExit):
                main.run(Mock(),cfg,None,Mock())
            convert.assert_called_once()
            self.assertEqual(depart.call_count,2)
