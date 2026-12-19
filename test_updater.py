import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import updater


class Updates(unittest.TestCase):
    def test_release(self):
        blob = b"fixture"
        meta = {"tag_name":"v1.0.1", "assets":[{"name":"NectarMacro.exe",
                "digest":"sha256:"+hashlib.sha256(blob).hexdigest()}]}
        def api():
            return io.BytesIO(json.dumps(meta).encode())
        with patch.object(updater,"VERSION","1.0.0"), tempfile.TemporaryDirectory() as tmp, patch.object(updater,"DATA",Path(tmp)), \
                patch.object(updater.sys,"frozen",True,create=True), \
                patch.object(updater.urllib.request,"urlopen") as request, \
                patch.object(updater.subprocess,"Popen") as run:
            request.side_effect = [api(), io.BytesIO(b"corrupt")]
            updater.launch()
            run.assert_not_called()
            request.side_effect = [api(),io.BytesIO(blob)]
            with self.assertRaises(SystemExit):
                updater.launch()
            run.assert_called_once()
            request.side_effect = OSError()
            with self.assertRaises(SystemExit):
                updater.launch()
            self.assertEqual(run.call_count,2)
            Path(tmp,".no-update").touch()
            updater.launch()
            self.assertEqual(run.call_count,2)

    def test_denied_updates(self):
        with patch.object(updater.sys,"frozen",True,create=True), patch.object(Path,"mkdir",side_effect=PermissionError), patch.object(updater.urllib.request,"urlopen") as network:
            updater.launch(download=False)
            self.assertIn("недоступна",updater.launch(start=False))
            network.assert_not_called()

    def test_separate_user_profile(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(updater.os.environ,LOCALAPPDATA=tmp):
            Path(tmp,"NectarMacro").write_text("keep")
            self.assertEqual(updater.profile(),Path(tmp,"NectarMacro-User"))
            self.assertEqual(Path(tmp,"NectarMacro").read_text(),"keep")
