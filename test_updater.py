import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import updater


class Updates(unittest.TestCase):
    def test_update(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp)/"source", Path(tmp)/"client"
            def git(*args):
                subprocess.run(["git", "-C", src, *args], check=True)
            src.mkdir()
            git("init","-q","-b","main")
            def publish(value):
                (src/"app.py").write_text(value)
                git("add","app.py")
                git("-c","user.name=test","-c","user.email=test@example.org",
                    "commit","-qm",value)
            publish("first")
            git("clone","-q",str(src),str(dst))
            with patch.object(updater,"ROOT",dst), patch.object(updater,"URL",str(src)):
                (dst/"config.json").write_text("private")
                publish("second")
                self.assertIn("Обновлено",updater.update())
                self.assertEqual((dst/"app.py").read_text(),"second")
                self.assertEqual((dst/"config.json").read_text(),"private")
                (dst/"app.py").write_text("local")
                publish("third")
                self.assertIn("пропущено",updater.update())
                self.assertEqual((dst/"app.py").read_text(),"local")
