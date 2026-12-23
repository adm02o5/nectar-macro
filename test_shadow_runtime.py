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
class ShadowRouteIntegration(unittest.TestCase):
 def test_only_hud_verified_frame_is_observed_and_errors_do_not_change_it(self):
  import main
  from unittest.mock import Mock,patch
  from contextlib import ExitStack
  shot=np.zeros((1040,1280,3),np.uint8)
  class StopAfterFirstFrame(Exception):pass
  io=Mock();report=Mock(); monitor=Mock()
  monitor.offer.side_effect=RuntimeError('observer failure must be ignored')
  context=Mock();context.__enter__=Mock(return_value=monitor);context.__exit__=Mock(return_value=False)
  with ExitStack() as stack:
   stack.enter_context(patch.object(main,'Monitor',return_value=context))
   stack.enter_context(patch.object(main.vision,'capture',return_value=shot))
   stack.enter_context(patch.object(main,'validate',return_value=['field']))
   stack.enter_context(patch.object(main,'Schedule'))
   check=stack.enter_context(patch.object(main.vision,'check_game',side_effect=[RuntimeError('HUD loading'),shot]))
   empty=stack.enter_context(patch.object(main.pine,'empty',side_effect=StopAfterFirstFrame))
   with self.assertRaises(StopAfterFirstFrame):main.run(io,dict(output='',_shadow_enabled=True,plan={'field':{'repeat':1}}),None,report)
   self.assertEqual(check.call_count,2);self.assertEqual(monitor.offer.call_count,1)
   self.assertIs(monitor.offer.call_args.args[0],shot);self.assertIs(empty.call_args.args[0],shot)
   context.__exit__.assert_called_once()
 def test_never_offer_on_hud_failure(self):
  import main
  from unittest.mock import Mock,patch
  from contextlib import ExitStack
  monitor=Mock();context=Mock();context.__enter__=Mock(return_value=monitor);context.__exit__=Mock(return_value=False)
  with ExitStack() as stack:
   stack.enter_context(patch.object(main,'Monitor',return_value=context))
   stack.enter_context(patch.object(main.vision,'capture',return_value=np.zeros((1040,1280,3),np.uint8)))
   stack.enter_context(patch.object(main,'validate',return_value=['field']))
   stack.enter_context(patch.object(main,'Schedule'))
   check=stack.enter_context(patch.object(main.vision,'check_game',side_effect=RuntimeError('HUD missing')))
   with self.assertRaisesRegex(RuntimeError,'HUD missing'):main.run(Mock(),dict(output='',_shadow_enabled=True,plan={'field':{'repeat':1}}),None,Mock())
   self.assertEqual(check.call_count,5);monitor.offer.assert_not_called();context.__exit__.assert_called_once()
if __name__=='__main__':unittest.main()
