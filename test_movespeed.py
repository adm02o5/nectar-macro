import unittest
from movespeed import estimate


class SpeedTest(unittest.TestCase):
    def test_known(self):
        start=[400,640,880,1120]
        for speed in [16,28,35,48]:
            pixels=240*.42/1.46*speed/28
            self.assertEqual(estimate(start,[x-pixels for x in start],start),speed)

    def test_reject(self):
        start=[400,640,880,1120]
        self.assertIsNone(estimate(start,start,start))
        self.assertIsNone(estimate(start,[330,570],start))
        self.assertIsNone(estimate(start,[330,570,810,1050],[370,610,850,1090]))
