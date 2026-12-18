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
            pine.home(self.io,self.cfg,lambda:self.shot,Mock())
        holds=self.io.hold.call_args_list
        self.assertEqual(holds.count(call("W",.32)),1)
        self.assertEqual(holds[0],call("W",4.8))
        self.assertNotIn(call("ESC",.1),holds)

    def test_reached(self):
        frames=iter([self.shot]*3+[self.shot.copy()]*2)
        with patch("pine.hint",side_effect=lambda f,n:f is not self.shot and n=="honey"):
            pine.home(self.io,self.cfg,lambda:next(frames),Mock())
        self.io.hold.assert_called_with("",.24)
