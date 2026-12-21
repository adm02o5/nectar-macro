import unittest
from pathlib import Path

from isolated import wayvnc_game_socket


class WayVNCPortabilityTests(unittest.TestCase):
    path = "/run/user/1000/bee-test/game.sock"

    def test_identifies_long_short_and_legacy_cli(self):
        for args in (
            ["wayvnc", "-S", "/tmp/ctl", "--unix-socket", self.path],
            ["/project/usr/bin/wayvnc", "-u", self.path],
            ["wayvnc", "unix:" + self.path],
        ):
            with self.subTest(args=args):
                self.assertEqual(wayvnc_game_socket(args), Path(self.path))

    def test_does_not_identify_unrelated_endpoints_or_processes(self):
        for args in (
            [],
            ["wayvnc"],
            ["not-wayvnc", "-u", self.path],
            ["wayvnc", "-S", self.path, "localhost"],
            ["wayvnc", "-C", "-u", "-S", self.path],
            ["wayvnc", self.path],
            ["wayvnc", "-u", "bee-test/game.sock"],
            ["wayvnc", "-u", "/tmp/other/game.sock"],
            ["wayvnc", "-u", "/tmp/bee-test/ctl"],
        ):
            with self.subTest(args=args):
                self.assertIsNone(wayvnc_game_socket(args))


if __name__ == "__main__":
    unittest.main()
