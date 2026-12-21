"""Offline coverage for imported data, camera/flight timing and conversion safety."""
import copy
import json
from pathlib import Path
import threading
import unittest
from unittest.mock import Mock, call, patch

import diagnostics
import main
import movement
import natro_convert as converter
import natro_routes as nr
import pine
import plans


class ImportedPaths(unittest.TestCase):
    def setUp(self):
        cfg = json.loads((main.ROOT/"config.default.json").read_text(encoding="utf-8"))
        self.cfg = dict(cfg, hive=2, route_mode=nr.MODES[1], route_bees=0, plan=plans.defaults(cfg))

    def test_reproducible_complete_catalog(self):
        routes = converter.build(converter.ROOT/"paths")
        self.assertEqual(routes,nr.catalog())
        self.assertEqual(len(routes),91)
        d = diagnostics.prepare(self.cfg,diagnostics.ALL_ROUTES,1,20)
        seen = set(d["_destinations"].values())
        for name in d["_paired"]:
            seen.update([d["plan"][name]["route"],d["plan"][name]["back"]])
        self.assertEqual(set(routes),seen)
        self.assertEqual(len(d["_paired"]),17)
        for key in d["_destinations"]:
            path,reason = diagnostics.path_for(d,key,d["_targets"][key])
            self.assertEqual(path,d["_destinations"][key])
            self.assertFalse(reason)

    def test_all_branches_and_slots(self):
        for route in nr.catalog():
            for hive in range(1,7):
                for mode in nr.MODES[1:]:
                    for bees in (0,11,12,24,25,26,50):
                        steps = nr.timeline(route,dict(self.cfg,hive=hive,route_mode=mode,route_bees=bees))
                        self.assertTrue(steps)
                        for i,(keys,t) in enumerate(steps):
                            if keys.startswith("#"):
                                continue
                            self.assertGreater(t,0)
                            self.assertLessEqual(set(keys.split()),nr.KEYS)
                            if "E" in keys.split():
                                self.assertGreater(i,0)
                                self.assertEqual(steps[i-1][0],"#prompt")

    def test_no_arbitrary_script_execution(self):
        for bad in ('Run "something"', 'DllCall("Foo")', 'send "{esc}"',
                    'nm_Walk(2, FwdKey)\nif (MoveMethod = "Walk") {\nRun "x"\n}',
                    'nm_Walk(2, FwdKey)\nJump(movements*) {\n}'):
            with self.assertRaises((ValueError,KeyError)):
                converter.compile_text(bad)

    def test_hive_reversal_and_speed(self):
        for slot in range(1,7):
            cfg = dict(self.cfg,hive=slot,speed=32)
            path = nr.timeline("gtq-black",cfg)
            self.assertAlmostEqual(path[1][1],(9.2*(7-slot)-4)*4/32)
            end = nr.timeline("wf-pinetree",cfg)
            self.assertEqual(("D",35*4/32) in end, slot!=4)

    def test_pine_cannon_and_returns(self):
        a = nr.timeline("gtf-pinetree",self.cfg)
        self.assertEqual(a[:4],[("#cannon",0),("#prompt",0),("E",.1),("D S",.925)])
        self.assertEqual(a.count(("D S SPACE",.055)),2)
        self.assertIn(("D S",4.5),a)
        self.assertEqual(a.count(("COMMA",.055)),4)
        b = nr.timeline("wf-pinetree",self.cfg)
        self.assertIn(("W",108*4/28),b)
        self.assertIn(("SPACE W",.2),b)
        fast = nr.timeline("wf-pinetree",dict(self.cfg,route_bees=25))
        self.assertIn(("#prompt",0), fast)
        self.assertEqual(fast.count(("LEFTSHIFT",.055)),2)
        self.assertNotIn(("#cannon",0),nr.timeline("gtf-pinetree",dict(self.cfg,route_mode=nr.MODES[2])))

    def test_prompt_required_for_fire(self):
        io=Mock()
        with patch("pine.cannon"),patch("pine.hint",return_value=False):
            with self.assertRaisesRegex(RuntimeError,"E отменена"):
                nr.execute(io,self.cfg,"gtf-pinetree",Mock(),Mock())
        io.sequence.assert_not_called()
        io.release.assert_called_once()

    def test_no_press_or_reset_on_missing_hive(self):
        io=Mock()
        cfg=dict(self.cfg,return_to_hive="wf-pinetree",pine_mode=True)
        with patch("pine.search",side_effect=RuntimeError("Не вижу свой улей")):
            with self.assertRaisesRegex(RuntimeError,"свой улей"):
                main.convert(io,cfg,Mock(),None,Mock())
        io.sequence.assert_called_once()
        self.assertTrue(all(c.args[0]=="" for c in io.hold.call_args_list))
        self.assertTrue(all("E" not in k.split() for k,_ in io.sequence.call_args.args[0]))

    def test_pine_conversion_end_to_end_simulated(self):
        cfg = diagnostics.prepare(self.cfg,pine.NAME,1,20)
        self.assertEqual(cfg["plan"][pine.NAME]["back"],"wf-pinetree")
        io,frame = Mock(), Mock()
        cfg.update(cfg["plan"][pine.NAME],return_to_hive="wf-pinetree",pine_mode=True)
        with patch("pine.cannon"),patch("pine.hint",return_value=True),patch("navigation.visible",return_value=True):
            main.navigation.depart(io,cfg,pine.NAME,frame,Mock())
        with patch("pine.search") as search,patch("pine.hint",return_value=True),patch("pine.empty",return_value=True):
            main.convert(io,cfg,frame,None,Mock())
        self.assertEqual(io.sequence.call_count,2)
        search.assert_called_once()
        self.assertIn(call("E",.12),io.hold.call_args_list)
        self.assertEqual(io.hold.call_args_list.count(call("",1)),3)

    def test_setup_preserves_native_paths(self):
        old=copy.deepcopy(self.cfg)
        n=nr.prepare(self.cfg)
        self.assertEqual(self.cfg,old)
        self.assertNotEqual(n["plan"][pine.NAME]["route"],old["plan"][pine.NAME]["route"])
        native=dict(self.cfg,route_mode="Nectar")
        self.assertIs(nr.prepare(native),native)

    def test_continuous_input_and_interruption(self):
        io=movement.Controls()
        io.down=set()
        io.done=False
        io.lock=threading.RLock()
        io.active=threading.Event()
        io.active.set()
        io.keys=io.mouse=Mock()
        io.sequence([("W",.001),("W SPACE",.001),("W",.001)])
        events=[c.args[2] for c in io.keys.write.call_args_list if c.args[1]==movement.k.KEY_W]
        self.assertEqual(events,[1,0])
        with patch("movement.time.sleep",side_effect=SystemExit):
            with self.assertRaises(SystemExit):
                io.sequence([("W SPACE",1)])
        self.assertFalse(io.down)

    def test_targeted_diagnostics_all_nonfield_paths(self):
        for n,key in nr.destinations(diagnostics.FIELDS).items():
            cfg = diagnostics.prepare(self.cfg,n,1,20)
            self.assertEqual(list(cfg["_targets"]),[n])
            self.assertEqual(diagnostics.path_for(cfg,n,cfg["_targets"][n]),(key,""))
            self.assertTrue(plans.validate(cfg["plan"]))

    def test_collection_action_needs_a_marker_on_arrival(self):
        cfg=nr.prepare(self.cfg)
        task=cfg["plan"]["Wealth Clock"]
        task.update(enabled=True,image="",action="E")
        with self.assertRaisesRegex(ValueError,"PNG"):
            plans.validate(cfg["plan"])
        task.update(action="—")
        self.assertTrue(plans.validate(cfg["plan"]))
