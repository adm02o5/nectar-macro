"""Diagnostic-only evidence for a spent return detour."""
import unittest
from unittest.mock import Mock, patch

import numpy as np
import pine


class ReturnLandmarkDiagnostics(unittest.TestCase):
    def test_red_shop_is_logged_but_not_retried_with_spent_detour(self):
        # A red wall above a grey ledge and yellow side floor matches the
        # existing shop rule, as seen passively in the parked game.
        frame=np.zeros((1040,1280,3), np.uint8)
        frame[90:365,995:]=(12,15,145)
        frame[550:840,1080:]=125
        frame[660:925,:390]=(15,195,225)
        self.assertTrue(pine.red_shop(frame))
        io,log=Mock(),[]
        cfg={"base_speed":28,"speed":28}
        with patch("pine.hint",return_value=False), patch("pine.blue_end",return_value=False), \
             patch("pine.hive_gap",return_value=False), patch("pads.row",return_value=None), \
             patch("pads.distant_row",return_value=False), \
             patch("pine.scene.predict",return_value=("tree",.96)):
            with self.assertRaisesRegex(RuntimeError,"Сохраняю пыльцу"):
                pine.approach_pads(io,cfg,lambda:frame,log.append,False)
        line=next(message for message in log if message.startswith("Ищу ориентиры"))
        self.assertIn("обход исчерпан",line)
        self.assertIn("допустимы: blue_end,",line)
        self.assertIn("1:tree:96%:нет:red_shop",line)
        self.assertIn("выбран кадр 3 (последний кадр), кандидат: без подтверждённого обхода",line)
        self.assertFalse(any(set(c.args[0].split()) & {"A","D","E","ESC","R","ENTER"}
                             for c in io.hold.call_args_list))

    def test_consensus_selected_frame_is_not_last_classifier_frame(self):
        empty=np.zeros((1040,1280,3),np.uint8)
        shop=empty.copy()
        shop[90:365,995:]=(12,15,145)
        shop[550:840,1080:]=125
        shop[660:925,:390]=(15,195,225)
        frames=iter([empty]*33+[shop,shop,empty])
        log=[]
        cfg={"base_speed":28,"speed":28}
        with patch("pine.hint",return_value=False), patch("pine.hive_gap",return_value=False), \
             patch("pads.row",return_value=None), patch("pads.distant_row",return_value=False), \
             patch("pine.scene.predict",side_effect=lambda f:("road",.99) if f is shop else ("tree",.96)), \
             patch("pine.detour") as detour:
            pine.approach_pads(Mock(),cfg,lambda:next(frames),log.append,True)
        self.assertIs(detour.call_args.args[4],shop)
        line=next(message for message in log if message.startswith("Ищу ориентиры"))
        self.assertIn("2:road:99%:нет:red_shop",line)
        self.assertIn("3:tree:96%:нет:нет",line)
        self.assertIn("выбран кадр 2 (red_shop:2/3), кандидат: red_shop",line)
