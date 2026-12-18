import unittest
from unittest.mock import Mock, patch, call
import numpy as np
import pine


class ReturnTests(unittest.TestCase):
    def setUp(self):
        self.io=Mock()
        self.shot=np.random.default_rng(42).integers(256,size=(1040,1280,3),dtype=np.uint8)
        self.cfg=dict(speed=35,base_speed=28,return_to_hive=pine.BACK)

    def test_motion(self):
        self.assertFalse(pine.stalled(self.shot,np.roll(self.shot,100,axis=1)))
        other=self.shot.copy()
        other[250:800,480:800]=0
        self.assertTrue(pine.stalled(self.shot,other))

    @patch("pine.hint",return_value=False)
    def test_wall(self,_):
        with self.assertRaisesRegex(RuntimeError,"без Reset"):
            pine.search(self.io,self.cfg,lambda:self.shot,Mock())
        holds=self.io.hold.call_args_list
        self.assertEqual(holds.count(call("S",.32)),1)
        self.assertNotIn(call("ESC",.1),holds)

    def test_reached(self):
        frames=iter([self.shot]*3+[self.shot.copy()]*2)
        with patch("pine.hint",side_effect=lambda f,n:f is not self.shot and n=="honey"):
            pine.search(self.io,self.cfg,lambda:next(frames),Mock())
        self.io.hold.assert_called_with("",.24)

    def test_pads(self):
        import pads,cv2
        f=np.zeros_like(self.shot)
        cv2.ellipse(f,(320,600),(190,98),0,0,360,(32,208,255),-1)
        cv2.ellipse(f,(320,600),(145,68),0,0,360,(255,255,255),-1)
        self.assertTrue(525<pads.row(f)<760)
        self.assertIsNone(pads.row(np.zeros_like(f)))
        pine.approach_pads(self.io,self.cfg,lambda:f,Mock())
        self.assertEqual(len([x for x in self.io.hold.call_args_list if x.args[0]=="W"]),1)

    @patch("pine.hint",return_value=False)
    @patch("pads.row",return_value=610)
    @patch("pine.scene.predict",side_effect=[("road",.99),("hive",.98)])
    def test_shop_before_hive(self,model,row,hint):
        pine.approach_pads(self.io,self.cfg,lambda:self.shot,Mock())
        self.assertEqual(model.call_count,2)
        self.assertEqual(sum(c.args[0]=="W" for c in self.io.hold.call_args_list),2)

    @patch("pine.hint",return_value=True)
    def test_no_move_when_honey_visible(self,hint):
        pine.sweep_back(self.io,self.cfg,lambda:self.shot,Mock())
        self.io.hold.assert_not_called()
