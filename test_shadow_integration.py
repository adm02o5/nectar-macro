"""Prove observer receives the already validated frame; never capture a second frame."""
import unittest
from unittest.mock import Mock,patch
import numpy as np
import main

class ShadowIntegration(unittest.TestCase):
 def test_validated_existing_frame_and_finally(self):
  io=Mock();f=np.zeros((1040,1280,3),np.uint8);report=Mock();shadow=Mock()
  cfg={'output':'','plan':{},'_shadow_enabled':True}
  with patch('shadow_advisory.Monitor',return_value=shadow),patch('main.validate',return_value=[]),patch('main.Schedule'),patch('main.vision.capture',return_value=f) as capture,patch('main.vision.check_game',return_value=f) as validate,patch('main.pine.empty',side_effect=RuntimeError('test stop')):
   with self.assertRaisesRegex(RuntimeError,'test stop'):main.run(io,cfg,None,report)
  capture.assert_called_once_with('',None);validate.assert_called_once_with(f);shadow.offer.assert_called_once();self.assertIs(shadow.offer.call_args.args[0],f);shadow.close.assert_called_once_with()
 def test_disabled_never_creates_observer(self):
  io=Mock();cfg={'_shadow_enabled':False}
  with patch('shadow_advisory.Monitor') as monitor,patch('main._run_with_shadow',return_value='done') as run:
   self.assertEqual(main.run(io,cfg,None),'done');monitor.assert_not_called();self.assertIsNone(run.call_args.args[-1])

if __name__=='__main__':unittest.main()
