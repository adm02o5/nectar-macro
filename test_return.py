import unittest
from unittest.mock import Mock, patch, call
import numpy as np
import pine


class ReturnTests(unittest.TestCase):
    def test_gap_with_obscured_right_wall(self):
        shot=np.zeros((1040,1280,3),np.uint8)
        self.assertFalse(pine.hive_gap(shot))
        shot[165:565,:480]=(15,180,210)
        self.assertTrue(pine.hive_gap(shot))
        shot[165:565,500:900]=255
        self.assertFalse(pine.hive_gap(shot))

    @patch("pine.hint",return_value=False)
    def test_retreat_until_row(self,_):
        with patch("pads.row",side_effect=[None,800,600]):
            pine.retreat_gap(self.io,lambda:self.shot,Mock())
        self.assertEqual(self.io.hold.call_args_list.count(call("S",.19)),3)

    def test_distant_pads_need_aligned_rims(self):
        from pads import distant_row
        f=np.zeros((1040,1280,3),np.uint8)
        for x in (100,450):
            f[280:300,x:x+200]=255
            self.assertFalse(distant_row(f))
            f[300:322,x:x+200]=(0,185,245)
        self.assertTrue(distant_row(f))

    def test_board(self):
        shot=np.full((1040,1280,3),(10,32,55),np.uint8)
        self.assertTrue(pine.leaderboard(shot))
        shot[:]=(0,210,255)
        self.assertFalse(pine.leaderboard(shot))

    def test_red_shop_requires_three_landmarks(self):
        shot=np.zeros((1040,1280,3),np.uint8)
        shot[95:435,400:830]=(0,0,120)
        shot[390:610,:365]=(0,210,255)
        self.assertFalse(pine.red_shop(shot))
        shot[80:580,890:1240]=125
        self.assertTrue(pine.red_shop(shot))
        shot[390:610,:365]=0
        self.assertFalse(pine.red_shop(shot))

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

    @patch("pine.scene.predict",return_value=("road",.99))
    def test_platform_and_fence(self,_):
        f=np.zeros_like(self.shot)
        self.assertFalse(pine.right_platform(f))
        f[710:910,740:1240]=(30,200,245)
        f[580:910,:380]=(35,140,35)
        self.assertTrue(pine.right_platform(f))
        self.assertFalse(pine.fence_visible(f))
        f[180:630,50:250]=180
        self.assertTrue(pine.fence_visible(f))

    @patch("pine.hint",return_value=False)
    @patch("pads.lane_height",side_effect=[None,610])
    def test_gap_before_first_pad(self,row,hint):
        shot=np.zeros_like(self.shot)
        shot[165:565,:480]=(15,180,210)
        pine.approach_pads(self.io,self.cfg,lambda:shot,Mock())
        self.assertEqual(self.io.hold.call_args_list.count(call("S",.19)),2)
        self.assertEqual(sum(c.args[0]=="W" for c in self.io.hold.call_args_list),1)

    @patch("pine.hint",return_value=False)
    @patch("pine.scene.predict",return_value=("hive",.97))
    @patch("pads.row",side_effect=[None]*34+[610])
    def test_pad_visible_after_settling(self,row,model,hint):
        shot=np.zeros_like(self.shot)
        pine.approach_pads(self.io,self.cfg,lambda:shot,Mock())
        self.assertEqual(row.call_count,35)

    @patch("pine.hint",return_value=False)
    @patch("pine.scene.predict",return_value=("road",.99))
    def test_unknown_location_still_stops(self,model,hint):
        shot=np.zeros_like(self.shot)
        with self.assertRaisesRegex(RuntimeError,"Сохраняю пыльцу"):
            pine.approach_pads(self.io,self.cfg,lambda:shot,Mock())

    def test_field_fence_needs_grass_and_posts(self):
        shot=np.zeros_like(self.shot)
        shot[230:270,460:1220]=158
        for x in (560,670,780,890):
            shot[164:370,x:x+36]=158
        self.assertFalse(pine.field_fence(shot))
        shot[400:900,650:]=(62,160,40)
        self.assertTrue(pine.field_fence(shot))
        shot[164:370,460:1220]=158
        self.assertFalse(pine.field_fence(shot))

    @patch("pine.field_fence",return_value=True)
    @patch("pine.blue_end",return_value=False)
    @patch("pine.hint",return_value=False)
    @patch("pine.approach_pads")
    def test_fence_detour_once(self,approach,*_):
        frame=Mock(return_value=self.shot)
        report=Mock()
        pine.detour(self.io,self.cfg,frame,report,self.shot)
        approach.assert_called_once_with(self.io,self.cfg,frame,report,False)
        self.assertEqual(self.io.hold.call_args_list.count(call("W SPACE",.15)),2)

    def test_shop_side_needs_ledge_floor_and_wall(self):
        shot=np.zeros_like(self.shot)
        shot[90:365,995:]=(12,15,145)
        shot[660:925,:390]=(15,195,225)
        self.assertFalse(pine.red_shop(shot))
        shot[550:840,1080:]=125
        self.assertTrue(pine.red_shop(shot))
        shot[660:925,:390]=0
        self.assertFalse(pine.red_shop(shot))

    @patch("pine.hint",return_value=False)
    @patch("pine.scene.predict",return_value=("tree",.56))
    @patch("pine.detour")
    def test_last_frame_occluded(self,detour,*_):
        blank=np.zeros_like(self.shot)
        shop=blank.copy()
        shop[90:365,995:]=(12,15,145)
        shop[660:925,:390]=(15,195,225)
        shop[550:840,1080:]=125
        frames=iter([blank]*33+[shop,shop,blank])
        pine.approach_pads(self.io,self.cfg,lambda:next(frames),Mock())
        self.assertIs(detour.call_args.args[4],shop)
