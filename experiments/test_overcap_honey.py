"""Review evidence of 105.9% saved pollen without allowing Reset or route input."""
import unittest
from unittest.mock import Mock,call,patch

import cv2
import numpy as np

from experiments import live_three_cycle as live
from experiments import overcap_honey as overcap


class OvercapHoneyTest(unittest.TestCase):
    def setUp(self):
        self.frame=np.zeros((1040,1280,3),np.uint8)

    def test_exact_retained_crops_require_two_fresh_make_honey_confirmations(self):
        root=live.ROOT/"experiments/live-three-cycle-20261220-191852"
        files=[root/f"initial-{i}-{r}.png" for i in (1,2) for r in ("hud","prompt")]
        if not all(p.is_file() for p in files):
            self.skipTest("Private scoped replay unavailable")
        poses=[]
        for i in (1,2):
            f=self.frame.copy()
            f[30:51,695:923]=cv2.imread(str(root/f"initial-{i}-hud.png"))
            f[55:155,415:867]=cv2.imread(str(root/f"initial-{i}-prompt.png"))
            self.assertEqual(live.optical_prompt(f),"Make Honey")
            self.assertIsNone(live.strict_count(f))
            self.assertIsNone(live.positive_honey_read(f,(None,None)))
            self.assertFalse(live.pine.empty(f))
            poses.append(f)
        read=Mock(side_effect=poses)
        def sample():
            f=read()
            count=live.overcap_honey_read(f,live.count_passes(f))
            self.assertEqual(count,(2775136,2620313))
            return {"count":count,"empty":False,"honey":True,"stop":False}
        io=Mock()
        self.assertEqual(live.stationary_preflight(io,sample,lambda:0),"old-pollen")
        self.assertEqual(read.call_count,2)
        self.assertEqual(io.hold.call_args_list,[call("",.55)])

    def test_exact_and_bounded_parser_rejects_wrong_separators_zero_and_overflow(self):
        self.assertEqual(overcap.bounded_overcap_pair("110/100"),(110,100))
        for text in ("111/100","100/100","99/100","0/0","107/0","-109/100",
                     "x 109/100","109/100 ...","10,9/100","109{100","105/100 106/100"):
            with self.subTest(text=text):
                self.assertIsNone(overcap.bounded_overcap_pair(text))

    def test_all_independent_exact_reads_must_agree(self):
        for readings,want in ((["109/100"]*3,(109,100)),
                              (["109/100","109/100","108/100"],None),
                              (["109/100","110/101","109/100"],None),
                              (["109/100","109/100","109{100"],None),
                              (["109/0"]*3,None),(["199/100"]*3,None)):
            with self.subTest(readings=readings),patch.object(overcap.quests,"ocr",side_effect=readings):
                self.assertEqual(overcap.read_overcap(self.frame),want)

    def test_legacy_in_range_or_prompt_vetoes_candidate_without_ocr(self):
        with patch.object(live.pine,"empty",return_value=False) as empty, \
             patch.object(live.pine,"hint",side_effect=lambda _f,n:n=="honey") as hint, \
             patch.object(live,"optical_prompt",return_value="Make Honey") as optical, \
             patch.object(overcap,"read_overcap",return_value=(109,100)) as read:
            self.assertIsNone(live.overcap_honey_read(self.frame,(None,(99,100))))
            empty.return_value=True
            self.assertIsNone(live.overcap_honey_read(self.frame,(None,None)))
            empty.return_value=False
            for bad in ("idle","stop"):
                hint.side_effect=lambda _f,n:n in ("honey",bad)
                self.assertIsNone(live.overcap_honey_read(self.frame,(None,None)))
            hint.side_effect=lambda _f,n:n=="honey"
            optical.return_value="Stop Making Honey"
            self.assertIsNone(live.overcap_honey_read(self.frame,(None,None)))
            read.assert_not_called()
            optical.return_value="Make Honey"
            self.assertEqual(live.overcap_honey_read(self.frame,(None,None)),(109,100))

    def test_conflicting_fresh_pairs_never_start_conversion(self):
        io=Mock()
        def data(n):
            return {"count":(n,100),"empty":False,"honey":True,"stop":False}
        sample=Mock(side_effect=[data(n) for n in (105,106)*4])
        self.assertIsNone(live.stationary_preflight(io,sample,lambda:0))
        self.assertTrue(all(c==call("",.55) for c in io.hold.call_args_list))
