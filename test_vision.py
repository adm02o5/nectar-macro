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

class BarRecovery(unittest.TestCase):
    def setUp(self):
        self.cfg=json.loads((plans.ROOT/"config.default.json").read_text())
        self.bad=np.zeros((1040,1280,3),np.uint8)
        self.good=self.bad.copy()
        self.good[49:53,700:919]=100
        self.good[49:53,700:810]=(0,220,220)

    def test_lower_strip_and_delayed_recovery(self):
        io=Mock()
        _,v=vision.read_or_pause(Mock(side_effect=[self.bad]*8+[self.good]),self.cfg,io,Mock())
        self.assertAlmostEqual(v,110/219)
        io.pause.assert_not_called()
        self.assertTrue(all(c.args[0]=="" for c in io.hold.call_args_list))

    def test_pause_resume(self):
        io=Mock()
        _,v=vision.read_or_pause(Mock(side_effect=[self.bad]*34+[self.good]),self.cfg,io,Mock())
        io.pause.assert_called_once()
        io.wait.assert_called_once()
        self.assertAlmostEqual(v,110/219)

    @patch("quests.ocr",return_value="2,452,509/2,476,888 (+5,565/sec)")
    def test_numeric(self,ocr):
        self.bad[35:42,710:750]=255
        _,value=vision.read_fill(lambda:self.bad,self.cfg,Mock(),Mock())
        self.assertAlmostEqual(value,2452509/2476888)
        for text in ("93/0","123/100","2,452,50%/2,476,888","63%"):
            ocr.return_value=text
            self.assertIsNone(vision.numeric_fill(self.bad,self.cfg))

    def test_dim_amber(self):
        image=self.bad.copy()
        image[25:54,700:919]=(110,110,110)
        image[25:54,700:858]=(75,102,148)
        self.assertAlmostEqual(vision.fill(image,self.cfg),158/219)

    def test_dim_olive_live_sample(self):
        image=self.bad.copy()
        image[25:54,700:919]=(110,110,110)
        olive=cv2.cvtColor(np.uint8([[[38,106,154]]]),cv2.COLOR_HSV2BGR)[0,0]
        image[25:54,700:845]=olive
        self.assertAlmostEqual(vision.fill(image,self.cfg),145/219)
