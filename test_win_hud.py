import unittest
import numpy as np
import cv2
import vision


class WindowsHUD(unittest.TestCase):
    def test_scales(self):
        image=np.zeros((1040,1280,3),np.uint8)
        image[30:51,645:693]=vision.HUD[:,:,None]
        image[30:51,345:393]=vision.HONEY_LABEL[:,:,None]
        image[24:55,700:919]=(40,200,40)
        for sx,sy in [(1,1),(.67,.96),(1.13,1.11),(.8,.8),(1.25,1.25),(.37,.72),(.28,.54),(1.78,1.78)]:
            f=cv2.warpAffine(image,np.float32([[sx,0,640*(1-sx)],[0,sy,9]]),(1280,1040))
            out=vision.check_game(f)
            self.assertGreater(out[30,710:910,1].mean(),185)
            np.testing.assert_array_equal(out[155:],f[155:])

    def test_blank(self):
        with self.assertRaises(RuntimeError):
            vision.check_game(np.zeros((1040,1280,3),np.uint8))

    def test_existing_hive(self):
        import startup
        from unittest.mock import Mock, patch
        with patch("startup.vision.check_game"), patch("startup.pine.hint",return_value=True):
            for value,expected in [(3,3),("auto",None)]:
                self.assertEqual(startup.claim(Mock(),dict(speed=28,hive=value),Mock(),Mock()),expected)

    def test_capture_error_is_not_loading(self):
        import startup
        from unittest.mock import Mock
        capture=Mock(side_effect=RuntimeError("Нет изображения в фоне"))
        with self.assertRaisesRegex(RuntimeError,"Нет изображения в фоне"):
            startup.claim(Mock(),dict(speed=28,hive=2),capture,Mock())

    def test_hidden_requires_fresh_frames(self):
        import startup
        from unittest.mock import Mock,patch
        io=Mock()
        io.session.changed_at=1
        with patch("startup.vision.check_game"):
            with self.assertRaises(RuntimeError):
                startup.verify_hidden(io,Mock(),Mock())
            startup.verify_hidden(io,lambda:setattr(io.session,"changed_at",2),Mock())


    def test_native_client_extremes_dual_anchor_and_world_coordinates(self):
        image=np.zeros((1040,1280,3),np.uint8)
        image[30:51,645:693]=vision.HUD[:,:,None]
        image[30:51,345:393]=vision.HONEY_LABEL[:,:,None]
        image[24:55,700:919]=(40,200,40)
        image[310:360,240:280]=(35,60,130)
        for width,height in ((3840,2160),(640,480),(640,520)):
            with self.subTest(client=(width,height)):
                sx,sy=1280/width,1040/height
                f=cv2.warpAffine(image,np.float32([[sx,0,640*(1-sx)],[0,sy,8]]),
                                 (1280,1040))
                out=vision.check_game(f)
                self.assertGreater(out[30,710:910,1].mean(),185)
                np.testing.assert_array_equal(out[155:],f[155:])

    def test_canonical_pollen_without_matching_honey_never_authorizes_input(self):
        import startup
        from unittest.mock import Mock,patch
        f=np.zeros((1040,1280,3),np.uint8)
        f[30:51,645:693]=vision.HUD[:,:,None]
        # Correct label, incorrect position/baseline.
        f[100:121,345:393]=vision.HONEY_LABEL[:,:,None]
        io=Mock()
        now=[0.]
        def hold(keys,seconds):
            self.assertEqual(keys,"")
            now[0]+=seconds
        io.hold.side_effect=hold
        with patch("startup.HUD_TIMEOUT",1.),patch("startup.time.monotonic",side_effect=lambda: now[0]):
            with self.assertRaisesRegex(RuntimeError,"не подтверждён"):
                startup.claim(io,dict(speed=28,hive=3),lambda:f,Mock())
        io.pointer.assert_not_called()

    def test_slow_capture_charged_to_deadline_and_reason_reported(self):
        import startup
        from unittest.mock import Mock,patch
        io=Mock(); report=Mock()
        now=[0.]; frame=np.zeros((1040,1280,3),np.uint8)
        def advance(seconds):
            now[0]+=seconds
        io.hold.side_effect=lambda keys,seconds: advance(seconds)
        def read():
            advance(3)
            return frame
        capture=Mock(side_effect=read)
        with patch("startup.HUD_TIMEOUT",8.),patch("startup.time.monotonic",side_effect=lambda: now[0]):
            with self.assertRaisesRegex(RuntimeError,"однотонный"):
                startup.claim(io,dict(speed=28,hive=3),capture,report)
        self.assertEqual(capture.call_count,3)
        self.assertTrue(all(c.args[0]=="" for c in io.hold.call_args_list))
        self.assertTrue(any("/8 с" in c.args[0] for c in report.call_args_list))
        io.pointer.assert_not_called()

    def test_pause_resume_does_not_spend_active_budget(self):
        import startup
        from unittest.mock import Mock,patch
        io=Mock(); now=[0.]; good=object()
        def hold(keys,seconds):
            self.assertEqual("",keys)
            now[0]+=seconds+3600
        io.hold.side_effect=hold
        with patch("startup.HUD_TIMEOUT",2.),patch("startup.time.monotonic",side_effect=lambda:now[0]), \
                patch("startup.vision.check_game",side_effect=[RuntimeError("loading"),good]):
            self.assertIs(good,startup.wait_for_hud(io,{},Mock(),Mock()))
        self.assertEqual(io.hold.call_count,2)

    def test_stalled_background_capture_fails_without_retry(self):
        import startup
        from unittest.mock import Mock
        io=Mock(); io.session.pending.is_alive.return_value=True
        capture=Mock(side_effect=RuntimeError("тайм-аут захвата"))
        with self.assertRaisesRegex(RuntimeError,"тайм-аут захвата"):
            startup.claim(io,dict(speed=28,hive=3,background=True),capture,Mock())
        capture.assert_called_once()
        io.pointer.assert_not_called()
