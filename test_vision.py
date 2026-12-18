import json
import unittest
from unittest.mock import Mock,patch
import cv2
import numpy as np
import navigation,quests,plans,tokens,vision,pine


class VisionTests(unittest.TestCase):
    def test_complete(self):
        text="Collect 356 Pollen from the Rose Field. Complete!\nCollect 10 Pollen from the Stump\nField. 1/10\nCollect 42 Honey Tokens. 3/42"
        self.assertEqual(quests.targets(text),["Stump Field","Honey Tokens"])

    def test_paths(self):
        cfg=json.loads((plans.ROOT/"config.default.json").read_text())
        data=plans.defaults(cfg)
        for name in plans.GROUPS[plans.FIELD]:
            path=data[name]["route"]
            self.assertTrue(path)
            self.assertEqual(plans.parse("\n".join(f"{k} {t}" for k,t in path)),path)

    def test_no_blind_input(self):
        f=np.zeros((1040,1280,3),np.uint8)
        with self.assertRaises(RuntimeError):vision.check_game(f)
        self.assertFalse(quests.opened(f))
        self.assertFalse(quests.offered(f,"Black Bear"))
        self.assertEqual(tokens.detect(f),[])

    def test_chase(self):
        io=Mock()
        with patch("tokens.detect",side_effect=[[(430,195,40,44,3)],[(438,195,45,43,3)]]):
            self.assertTrue(tokens.chase(io,Mock(),Mock()))
        self.assertEqual(io.hold.call_args_list[0].args[0],"D W")
        self.assertEqual(io.hold.call_args_list[-1].args[0],"A S")

    def test_correction(self):
        io=Mock()
        with patch("navigation.coverage",side_effect=[np.array([.7,.1]),np.array([.7,.4])]):
            self.assertTrue(navigation.correct(io,Mock(),"Pine Tree Forest",Mock()))
        io.hold.assert_any_call("A",.16)

class BarTests(unittest.TestCase):
    def test_tinted_bar_and_red(self):
        cfg=json.loads((plans.ROOT/"config.default.json").read_text())
        f=np.zeros((1040,1280,3),np.uint8)
        f[25:54,700:919]=(110,110,110)
        f[25:54,700:756]=(80,226,60)
        f[25:54,810:865]=(134,85,79)
        self.assertAlmostEqual(vision.fill(f,cfg),56/219)
        f[25:54,700:919]=(53,38,215)
        self.assertEqual(vision.fill(f,cfg),1)

    def test_retry(self):
        cfg=json.loads((plans.ROOT/"config.default.json").read_text())
        bad=np.zeros((1040,1280,3),np.uint8)
        good=bad.copy()
        good[25:54,700:919]=100
        io=Mock()
        _,v=vision.read_fill(Mock(side_effect=[bad,good]),cfg,io,Mock())
        self.assertEqual(v,0)
        io.hold.assert_called_once_with("",.25)
        with self.assertRaises(RuntimeError):
            vision.read_fill(lambda:bad,cfg,io,Mock())

class ReturnTests(unittest.TestCase):
    def test_pine_fence(self):
        shot=np.zeros((1040,1280,3),np.uint8)
        self.assertFalse(pine.near_fence(shot))
        shot[190:530,120:1160]=[80,150,60]
        self.assertFalse(pine.near_fence(shot))
        for x in range(120,1160,130):
            shot[190:530,x:x+66]=145
        shot[300:355,120:1160]=145
        self.assertTrue(pine.near_fence(shot))
