"""Replay manual camera input with fake time and fake devices (no Sober)."""
import pathlib
import shlex
import shutil
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent
LIBS = ["sdl2", "wayland-client", "libvncclient"]


class ManualCameraReplay(unittest.TestCase):
    def test_right_drag_and_release(self):
        if not (shutil.which("cc") and shutil.which("pkg-config")):
            self.skipTest("C compiler and pkg-config needed")
        if subprocess.run(["pkg-config", "--exists", *LIBS]).returncode:
            self.skipTest("native viewer development libraries needed")
        flags = shlex.split(subprocess.check_output(
            ["pkg-config", "--cflags", "--libs", *LIBS], text=True))
        with tempfile.TemporaryDirectory() as tmp:
            replay = pathlib.Path(tmp) / "manual-camera-replay"
            subprocess.run(["cc", "-std=gnu11", "test_camera_manual.c", "pointer.c",
                            "-o", str(replay), *flags], check=True, cwd=ROOT)
            subprocess.run([str(replay)], check=True, timeout=5)


if __name__ == "__main__":
    unittest.main()
