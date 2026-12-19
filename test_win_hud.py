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
