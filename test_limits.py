import unittest
from unittest.mock import Mock, patch
from tasks.routes import gather


class OptionalLimits(unittest.TestCase):
    def run_gather(self, rounds=0, minutes=0, interrupt=lambda:False):
        cfg=dict(max_rounds=rounds,minutes=minutes,pattern="Stationary",
                 full=.9,step=.1,base_speed=28,speed=28)
        read=Mock(side_effect=[.24]*12+[.91,.92])
        with patch("tasks.routes.time.monotonic",side_effect=[0]+[1000]*20):
            return gather(Mock(),cfg,read,interrupt)

    def test_only_backpack(self):
        self.assertEqual(self.run_gather(),"Порог заполнения")

    def test_rounds_only(self):
        self.assertEqual(self.run_gather(rounds=10),"Лимит кругов")

    def test_time_only(self):
        self.assertEqual(self.run_gather(minutes=15),"Лимит времени")

    def test_interrupt(self):
        self.assertEqual(self.run_gather(interrupt=lambda:True),"Задача в очереди")
