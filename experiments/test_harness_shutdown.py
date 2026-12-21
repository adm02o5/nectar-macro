"""Harmless local tests of cooperative shutdown and exact private evidence."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import signal
import socket
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from experiments import harness_shutdown as shutdown


_CHILD=r"""
import signal,sys,time
from experiments.harness_shutdown import CooperativeStop,CooperativeStopSignals
old=signal.getsignal(signal.SIGTERM),signal.getsignal(signal.SIGHUP)
stop=CooperativeStopSignals()
stop.install()
try:
    try:
        print("READY",flush=True)
        while True: time.sleep(.02)
    except CooperativeStop as e:
        print("STOP",signal.Signals(e.signum).name,flush=True)
    finally:
        stop.begin_cleanup()
        print("CLEANING",flush=True)
        time.sleep(.12)
        print("CLEANED",flush=True)
finally:
    stop.restore()
print("RESTORED",old==(signal.getsignal(signal.SIGTERM),signal.getsignal(signal.SIGHUP)),flush=True)
"""


class CooperativeShutdownTest(unittest.TestCase):
    def start_harmless_child(self):
        child=subprocess.Popen([sys.executable,"-B","-c",_CHILD],text=True,
                               stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        self.addCleanup(child.stdout.close)
        self.addCleanup(child.stderr.close)
        self.addCleanup(lambda:child.kill() if child.poll() is None else None)
        self.assertEqual(child.stdout.readline().strip(),"READY")
        return child

    @unittest.skipUnless(hasattr(signal,"SIGHUP"),"requires Unix signals")
    def test_hup_term_run_cleanup_and_ignore_repeat_during_cleanup_then_restore(self):
        for name in ("SIGHUP","SIGTERM"):
            with self.subTest(name=name):
                child=self.start_harmless_child()
                sig=getattr(signal,name)
                child.send_signal(sig)
                self.assertEqual(child.stdout.readline().strip(),f"STOP {name}")
                self.assertEqual(child.stdout.readline().strip(),"CLEANING")
                child.send_signal(sig)
                out,err=child.communicate(timeout=4)
                self.assertIn("CLEANED",out)
                self.assertIn("RESTORED True",out)
                self.assertEqual((child.returncode,err),(0,""))

    @unittest.skipUnless(hasattr(signal,"SIGKILL"),"requires Unix signals")
    def test_sigkill_cannot_run_cleanup(self):
        child=self.start_harmless_child()
        child.kill()
        out,_=child.communicate(timeout=4)
        self.assertEqual(child.returncode,-signal.SIGKILL)
        self.assertNotIn("CLEANED",out)

    def test_request_is_single_and_normal_restore_does_not_change_sigint(self):
        old_hup=signal.getsignal(signal.SIGHUP)
        old_term=signal.getsignal(signal.SIGTERM)
        old_int=signal.getsignal(signal.SIGINT)
        stop=shutdown.CooperativeStopSignals()
        stop.install()
        try:
            self.assertEqual(signal.getsignal(signal.SIGINT),old_int)
            with self.assertRaises(shutdown.CooperativeStop) as signaled:
                stop.request(signal.SIGHUP,None)
            self.assertEqual(signaled.exception.signum,signal.SIGHUP)
            stop.request(signal.SIGTERM,None)
        finally:
            stop.begin_cleanup()
            stop.restore()
        self.assertEqual(signal.getsignal(signal.SIGHUP),old_hup)
        self.assertEqual(signal.getsignal(signal.SIGTERM),old_term)


class PrivateOwnershipRecordTest(unittest.TestCase):
    def test_ownership_is_atomic_private_and_has_no_secrets_or_unrelated_pids(self):
        with TemporaryDirectory() as d, ExitStack() as stack:
            root=Path(d);output=root/"evidence";output.mkdir(mode=0o700)
            private=root/"bee-private-test";private.mkdir(mode=0o700)
            marker=private/"one-cycle.log";marker.write_text("not read by record")
            control=private/"game.sock";display=root/"wayland-91"
            for p in (control,display):
                sock=stack.enter_context(socket.socket(socket.AF_UNIX))
                sock.bind(str(p))  # no listener, connection, game or network
            fake=SimpleNamespace(address=control,jobs=[SimpleNamespace(pid=os.getpid())])
            with patch.object(shutdown,"_flatpak_pid",return_value=os.getpid()) as lookup:
                shutdown.record_private_run(output,fake,root,display.name,"1234")
            lookup.assert_called_once_with("1234")
            path=output/"private-run-ownership.json"
            record=json.loads(path.read_text())
            self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o600)
            self.assertEqual(sorted(p.name for p in output.iterdir()),[path.name])
            self.assertEqual(record["boot_epoch"],
                             Path("/proc/sys/kernel/random/boot_id").read_text().strip())
            self.assertEqual(record["flatpak"]["instance"],"1234")
            self.assertEqual(record["harness"]["pid"],os.getpid())
            self.assertEqual(record["private"]["input_socket"]["inode"],control.stat().st_ino)
            self.assertEqual(record["private"]["display_socket"]["inode"],display.stat().st_ino)
            self.assertEqual(record["private"]["log_marker"]["inode"],marker.stat().st_ino)
            self.assertEqual(record["harness"]["start_ticks"],record["flatpak"]["start_ticks"])
            self.assertNotIn("not read by record",path.read_text())
            self.assertNotIn("environ",path.read_text())

    def test_ambiguous_or_missing_identity_refuses_to_leave_a_partial_file(self):
        with TemporaryDirectory() as d:
            root=Path(d);out=root/"evidence";out.mkdir(mode=0o700)
            fake=SimpleNamespace(address=root/"not-private"/"game.sock",jobs=[])
            with patch.object(shutdown,"_flatpak_pid") as lookup:
                with self.assertRaises(RuntimeError):
                    shutdown.record_private_run(out,fake,root,"wayland-4","0123")
            lookup.assert_not_called()
            with patch.object(shutdown.os,"replace",side_effect=OSError("no replace")):
                with self.assertRaises(OSError):
                    shutdown._atomic_private_json(out,"private-run-ownership.json",{"schema":1})
            self.assertEqual(list(out.iterdir()),[])

    def test_changed_same_named_socket_is_not_a_valid_identity(self):
        with TemporaryDirectory() as d, ExitStack() as stack:
            root=Path(d);output=root/"evidence";output.mkdir(mode=0o700)
            private=root/"bee-private-test";private.mkdir(mode=0o700)
            (private/"one-cycle.log").touch()
            control=private/"game.sock";display=root/"wayland-91"
            sockets=[]
            for p in (control,display):
                sock=stack.enter_context(socket.socket(socket.AF_UNIX))
                sock.bind(str(p))
                sockets.append(sock)
            fake=SimpleNamespace(address=control,jobs=[SimpleNamespace(pid=os.getpid())])
            def replace_input(_instance):
                control.unlink()
                sock=stack.enter_context(socket.socket(socket.AF_UNIX))
                sock.bind(str(control))
                return os.getpid()
            with patch.object(shutdown,"_flatpak_pid",side_effect=replace_input):
                with self.assertRaisesRegex(RuntimeError,"ownership changed"):
                    shutdown.record_private_run(output,fake,root,display.name,"1234")
            self.assertEqual(list(output.iterdir()),[])

    def test_flatpak_identity_uses_only_exact_instance_and_app_row(self):
        with patch.object(shutdown.subprocess,"check_output",return_value=(
                "01 10 org.example.Other\n01 20 org.vinegarhq.Sober\n"
                "02 30 org.vinegarhq.Sober\n")):
            self.assertEqual(shutdown._flatpak_pid("01"),20)
            with self.assertRaises(RuntimeError):
                shutdown._flatpak_pid("99")
        with patch.object(shutdown.subprocess,"check_output",return_value=(
                "01 20 org.vinegarhq.Sober\n01 21 org.vinegarhq.Sober\n")):
            with self.assertRaises(RuntimeError):
                shutdown._flatpak_pid("01")
