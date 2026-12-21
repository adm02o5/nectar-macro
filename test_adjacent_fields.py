"""Offline guards for the front meadow, hive lane and quest start."""
from unittest import TestCase
from unittest.mock import patch, Mock, call

import cv2
import numpy as np

import navigation
import pine
import quests


class FrontMeadowTest(TestCase):
    def setUp(self):
        self.image=np.zeros((1040,1280,3),np.uint8)
        self.image[375:920]=(45,160,45)

    def test_late_pollen_vetoes_respawn(self):
        io=Mock()
        with patch("pine.empty",side_effect=[True,True,False]):
            with self.assertRaisesRegex(RuntimeError,"Reset отменён"):
                pine.require_empty(io,lambda:self.image)
        self.assertEqual(io.hold.call_args_list,[call("",.25),call("",.25)])

    def test_dandelion_requires_all_three_features(self):
        for x in (150,300,960):
            cv2.circle(self.image,(x,550),15,(240,240,240),-1)
            cv2.circle(self.image,(x,550),5,(0,175,250),-1)
        with patch("pine.field_fence",return_value=True) as fence, \
             patch("pads.distant_row",return_value=True) as row:
            self.assertTrue(navigation.dandelion_landmarks(self.image))
            fence.return_value=False
            self.assertFalse(navigation.dandelion_landmarks(self.image))
            fence.return_value=True
            row.return_value=False
            self.assertFalse(navigation.dandelion_landmarks(self.image))
            row.return_value=True
            self.image[:,900:]=(45,160,45)
            self.assertFalse(navigation.dandelion_landmarks(self.image))

    def test_grass_alone_does_not_trigger_second_crossing(self):
        io=Mock()
        cfg={"return_to_hive":navigation.BACK["Dandelion Field"]}
        with patch("pine.hint",side_effect=[False,False,False,False,True,True]), \
             patch("pine.hive_gap",side_effect=[True,False]), \
             patch("pine.retreat_gap",return_value=True), \
             patch("pine.scene.predict",return_value=("grass",1)), \
             patch("pine.meadow",return_value=True), \
             patch("pine.cross_meadow") as cross:
            pine.search(io,cfg,lambda:self.image,Mock())
        cross.assert_not_called()
        self.assertIn(call("A",.36),io.hold.call_args_list)

    def test_uncertain_backpack_cancels_npc_reset_even_at_hive(self):
        io=Mock()
        cfg={"npc":"Black Bear","npc_path":[["W",.2]],"reset":[["@ESC",.1]]}
        with patch("quests.offered",return_value=False), \
             patch("pine.empty",side_effect=[True,True,False]), \
             patch("tasks.routes.route") as route:
            with self.assertRaisesRegex(RuntimeError,"рюкзак"):
                quests.visit(io,cfg,lambda:self.image,Mock())
        route.assert_not_called()

    def test_fresh_claim_needs_three_own_hive_frames_to_skip_reset(self):
        cfg={"npc":"Black Bear","npc_path":[["W",.2]],"reset":[["@ESC",.1]]}
        for last in (True,False):
            with self.subTest(last_idle=last), patch("quests.offered",return_value=False), \
                 patch("pine.empty",return_value=True), patch("pine.hint",side_effect=[True,True,last]), \
                 patch("pine.at_hive",return_value=True), patch("quests.talk"), \
                 patch("quests.JOURNAL",Mock(**{"exists.return_value":False})), \
                 patch("quests.scan",return_value=("quest",[])),patch("tasks.routes.route") as route:
                quests.visit(Mock(),cfg,lambda:self.image,Mock(),fresh_claim=True)
                expected=[cfg["npc_path"]] if last else [cfg["reset"],cfg["npc_path"]]
                self.assertEqual([item.args[2] for item in route.call_args_list],expected)
