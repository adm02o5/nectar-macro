"""Offline replay of private HUD observations, with no game or network."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import numpy as np

import startup
import vision
from experiments.await_hud_trace import AwaitHudTrace


def canvas(value=0):
    return np.full((1040,1280,3),value,np.uint8)


class AwaitHudTraceTest(unittest.TestCase):
    def test_stock_verdicts_unchanged_and_hud_ends_collection(self):
        clock=Mock(side_effect=[0.2,.6,1.,8.,15.,22.,22.01])
        trace=AwaitHudTrace(clock)
        trace.launch_submitted()
        trace.private_owned(lambda:True)
        dark,flat,scene=canvas(),canvas(120),canvas()
        scene[:,640:]=230
        hud=scene.copy()
        h,w=vision.HUD.shape
        hud[19:19+h,630:630+w]=vision.HUD[:,:,None]
        for frame in (dark,flat,scene):
            with self.assertRaisesRegex(RuntimeError,"Интерфейс Bee Swarm не виден"):
                trace.check(vision.check_game,frame)
        self.assertIs(trace.check(vision.check_game,hud),hud)
        trace.check(vision.check_game,hud)
        trace.finish_await()
        self.assertEqual(trace.checked,4)
        self.assertEqual([r["state"] for r in trace.samples],
                         ["blank_dark","flat_surface","nonempty_surface","verified_hud"])
        self.assertIsNone(trace.last_rejected)
        self.assertEqual({k for row in trace.samples for k in row},
                         {"state","sample_number","elapsed_s","last_rejected","luma_mean_binned",
                          "luma_spread_binned","change_from_previous_binned"})

    def test_exact_same_180_reads_and_control_log_on_startup_timeout(self):
        def replay(enabled):
            read=Mock(return_value=canvas())
            io=Mock()
            clock=Mock(side_effect=[j*.5 for j in range(181)])
            trace=AwaitHudTrace(clock) if enabled else None
            if trace:
                trace.private_owned(lambda:True)
            guard=Mock(side_effect=RuntimeError("no HUD"))
            def scoped(frame):
                return trace.check(guard,frame) if trace else guard(frame)
            try:
                with patch.object(startup.vision,"check_game",scoped):
                    with self.assertRaisesRegex(RuntimeError,"Bee Swarm не загрузился"):
                        startup.claim(io,{"hive":3,"speed":28},read,Mock())
            finally:
                if trace:trace.finish_await()
            return trace,read.call_count,io.hold.call_args_list,io.sock.sendall.call_count
        trace,*on=replay(True)
        _,*off=replay(False)
        self.assertEqual(on,off)
        self.assertEqual(on[0],180)
        self.assertEqual(on[2],0)
        self.assertEqual(trace.checked,180)
        self.assertLessEqual(len(trace.samples),trace.MAX_SAMPLES)
        self.assertTrue(trace.samples[-1]["last_rejected"])
        self.assertEqual(trace.samples[-1]["sample_number"],180)
        self.assertIsNone(trace.accepted)
        with TemporaryDirectory() as d:
            trace.export(d)
            self.assertEqual([p.name for p in Path(d).iterdir()],["await-hud.json"])
            result=json.loads((Path(d)/"await-hud.json").read_text())
            self.assertIsNone(result["stock_hud_verified_s"])
            self.assertEqual(result["stock_checks_before_hud"],180)
            self.assertFalse(any(isinstance(v,list) for row in result["samples"] for v in row.values()))

    def test_unverified_source_never_measures_or_retains_pre_hud_pixels(self):
        trace=AwaitHudTrace(lambda:1.)
        trace.private_owned(lambda:False)
        base=Mock(side_effect=RuntimeError("no HUD"))
        with patch("experiments.await_hud_trace.cv2.cvtColor") as convert:
            with self.assertRaises(RuntimeError):trace.check(base,canvas(140))
            self.assertIsNone(trace.last_rejected)
            trace.finish_await()
            convert.assert_not_called()
        self.assertEqual(trace.samples,[])

    def test_non_hud_errors_retain_original_exception_and_bad_shape_no_visual(self):
        trace=AwaitHudTrace(lambda:1.)
        trace.private_owned(lambda:True)
        problem=ValueError("capture invalid")
        with self.assertRaises(ValueError) as caught:
            trace.check(Mock(side_effect=problem),None)
        self.assertIs(problem,caught.exception)
        with self.assertRaises(RuntimeError):
            trace.check(Mock(side_effect=RuntimeError("no HUD")),canvas()[:250,:250])
        trace.finish_await()
        self.assertEqual(trace.samples,[])
