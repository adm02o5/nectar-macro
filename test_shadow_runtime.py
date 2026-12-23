import unittest,queue,time
import numpy as np
import shadow_advisory as a
from shadow_runtime import Observer,combine,LABELS
class ShadowTests(unittest.TestCase):
 def test_weights_and_prediction(self):
  o=Observer()
  for f in (np.zeros((383,640,3),np.uint8),np.zeros((1040,1280,3),np.uint8)):
   z=o.score(f);self.assertTrue(z['advisory_only']);self.assertEqual(z['movement'],'not_evaluated');self.assertEqual(z['row_confirmation'],z['baseline_observer']=='multi_visible');self.assertEqual(z['row_confirmation'],z['observer']=='multi_visible')
  with self.assertRaises(ValueError):o.score(np.zeros((400,600,3),np.uint8))
 def test_all_pairs(self):
  for b in LABELS:
   for c in LABELS:
    z=combine(b,c);self.assertEqual(z=='multi_visible',b=='multi_visible')
    if b!='abstain':self.assertEqual(z,b)
 def test_disabled_no_callback(self):
  q=queue.Queue()
  with a.Monitor(q.put,enabled=False) as m:m.offer(np.zeros((383,640,3),np.uint8),'test')
  self.assertTrue(q.empty())
 def test_async_smoke(self):self.assertTrue(a.smoke())
if __name__=='__main__':unittest.main()
