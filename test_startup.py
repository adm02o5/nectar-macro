import unittest
from unittest.mock import Mock, patch
import numpy as np
import startup


class JoinTest(unittest.TestCase):
    def test_order(self):
        for slot in range(1,7):
            order = startup.slots(slot)
            self.assertEqual(order[0],slot)
            self.assertEqual(sorted(order),list(range(1,7)))

    def test_spawn(self):
        image=np.zeros((1040,1280,3),np.uint8)
        self.assertFalse(startup.spawn(image))
        for x in (400,640,875):
            image[382:410,x-60:x+60]=255
        self.assertTrue(startup.spawn(image))

    @patch("startup.vision.check_game",side_effect=lambda f:f)
    @patch("startup.spawn",return_value=True)
    @patch("startup.pine.hint",side_effect=lambda f,k:f==k)
    def test_taken(self,*mocks):
        io=Mock(x=640,y=520)
        frames=iter(["start","start","start","start","occupied","start","claim","claim","idle"])
        result=startup.claim(io,dict(hive=3,speed=28),lambda:next(frames),Mock())
        self.assertEqual(result,2)
        io.hold.assert_any_call("E",.12)

    def test_auto(self):
        for value in ("Авто", "auto"):
            self.assertEqual(startup.slots(value), [4,5,6,3,2,1])
        self.assertEqual(startup.preference("Авто"), "auto")
        self.assertEqual(startup.preference("3"), 3)

    @patch("startup.pine.hint",side_effect=lambda f,k:f==k)
    def test_sweep(self,_):
        frames=iter(["trade","claim","trade","claim","claim","idle"])
        io=Mock()
        self.assertEqual(startup.rescan(io,lambda:next(frames),1,1,Mock()),2)
        self.assertEqual(sum(c.args[0]=="E" for c in io.hold.call_args_list),1)

    @patch("startup.pine.hint",return_value=False)
    def test_unrelated_prompt(self,_):
        io=Mock()
        with self.assertRaisesRegex(RuntimeError,"Claim Hive"):
            startup.rescan(io,lambda:"trade",6,1,Mock())
        self.assertFalse(any(c.args[0]=="E" for c in io.hold.call_args_list))


class NightSpawnTest(unittest.TestCase):
    def test_dim_discs_need_four_aligned_tops_including_center(self):
        f=np.zeros((1040,1280,3),np.uint8)
        for x in (405,640,875,1110):
            f[383:405,x-55:x+55]=190
        self.assertTrue(startup.spawn(f))
        f[:,1050:]=0
        self.assertFalse(startup.spawn(f))
        f[388:410,1055:1165]=190
        self.assertFalse(startup.spawn(f))
