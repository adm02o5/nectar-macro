from unittest import TestCase
from unittest.mock import patch
import performance,scene
import numpy as np

class Profiles(TestCase):
    def test_select(self):
        for threads,ram,ms,mode in [(2,16,5,"Lite"),(16,4,8,"Lite"),(8,16,36,"Lite"),
                                     (6,16,8,"Balanced"),(12,31,17,"Balanced"),(12,32,8,"Performance")]:
            self.assertEqual(performance.choose(threads,ram,ms),mode)

    def test_fallback(self):
        with patch.object(scene,"MODEL",None):
            self.assertEqual(scene.predict(None),("unknown",0.))

    def test_model(self):
        name,p=scene.predict(np.zeros((1040,1280,3),np.uint8))
        self.assertIn(name,("pine","road","tree","hive"))
        self.assertTrue(0<=p<=1)
