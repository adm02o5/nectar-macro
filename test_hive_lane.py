"""Regression checks for the right sweep, independent of the live client."""
import unittest
from unittest.mock import Mock,patch,call
import cv2
import numpy as np
import pine
import pads


class HiveLane(unittest.TestCase):
    def setUp(self):
        self.blank=np.zeros((1040,1280,3),np.uint8)
        self.edge=self.blank.copy()
        area=self.edge[355:872,460:1216]
        area[:]=(64,98,132)
        cv2.fillPoly(area,[np.int32([[0,0],[298,0],[724,516],[0,516]])],(0,145,145))
        self.lane=self.blank.copy()
        for x in (335,995):
            cv2.ellipse(self.lane,(x,590),(166,88),0,0,360,(12,189,229),-1)
            cv2.ellipse(self.lane,(x,581),(143,50),0,0,360,(248,248,248),-1)

    def test_two_discs_and_edge_are_distinct(self):
        self.assertTrue(pads.slab_edge(self.edge))
        self.assertFalse(pads.slab_edge(cv2.flip(self.edge,1)))
        self.assertFalse(pads.slab_edge(self.lane))
        self.assertTrue(pads.facing_row(self.lane))
        self.lane[:,650:]=0
        self.assertFalse(pads.facing_row(self.lane))

    @patch('pine.hint',return_value=False)
    def test_retreat_waits_for_two_matches(self,_):
        io=Mock()
        pine.retreat_slab(io,Mock(side_effect=[self.lane,self.blank,self.lane,self.lane.copy()]),Mock())
        self.assertEqual(io.hold.call_args_list.count(call('S',.18)),2)
        self.assertEqual({x.args[0] for x in io.hold.call_args_list},{'','S'})

    @patch('pine.hint',return_value=False)
    def test_no_random_jump_or_reset_at_slab(self,_):
        io=Mock()
        with self.assertRaisesRegex(RuntimeError,"без Reset"):
            pine.retreat_slab(io,lambda:self.edge,Mock())
        self.assertEqual(io.hold.call_args_list.count(call("S",.18)),6)
        self.assertEqual({x.args[0] for x in io.hold.call_args_list},{'','S'})

    def test_clipped_disc_and_overhead_tool_do_not_create_lane(self):
        f=self.blank.copy()
        cv2.rectangle(f,(0,610),(210,960),(10,170,230),-1)
        cv2.rectangle(f,(0,639),(156,940),(255,255,255),-1)
        cv2.rectangle(f,(410,180),(640,360),(10,170,230),-1)
        cv2.rectangle(f,(445,209),(597,330),(255,255,255),-1)
        self.assertTrue(460<pads.row(f)<720)
        self.assertIsNone(pads.lane_height(f))
        self.assertTrue(520<pads.lane_height(self.lane)<660)
