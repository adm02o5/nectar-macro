"""Cooperative signals and a private manual-recovery record for the finite harness.

No signal handler can recover from SIGKILL or an executor loss that sends no
signal. This module neither supervises from a detached process nor stops games
by name. The existing harness watchdog and ownership-specific cleanup remain.
"""
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import tempfile


class CooperativeStop(SystemExit):
    def __init__(self,signum):
        self.signum=signum
        super().__init__(1)


class CooperativeStopSignals:
    def __init__(self):
        self.prior={}
        self.requested=None
        self.cleaning=False

    def install(self):
        for signum in (signal.SIGHUP,signal.SIGTERM):
            self.prior[signum]=signal.getsignal(signum)
            signal.signal(signum,self.request)

    def request(self,signum,_frame):
        if self.cleaning or self.requested is not None:
            return
        self.requested=signum
        raise CooperativeStop(signum)

    def begin_cleanup(self):
        self.cleaning=True

    def restore(self):
        for signum,handler in self.prior.items():
            signal.signal(signum,handler)
        self.prior.clear()


def _file_identity(path,expect,uid):
    info=path.lstat()
    if not expect(info.st_mode) or info.st_uid!=uid:
        raise RuntimeError("Private run ownership evidence did not match")
    return {"device":info.st_dev,"inode":info.st_ino,"uid":info.st_uid}


def _proc_identity(pid,uid):
    if not isinstance(pid,int) or pid<2:
        raise RuntimeError("Invalid owned process identity")
    proc=Path("/proc")/str(pid)
    if proc.stat().st_uid!=uid:
        raise RuntimeError("Private process owner was not confirmed")
    # Stat fields after the final ')' begin at field 3; field 22 is start time.
    fields=(proc/"stat").read_text().rsplit(")",1)[1].split()
    return {"pid":pid,"start_ticks":int(fields[19]),"uid":uid}


def _flatpak_pid(instance):
    if not isinstance(instance,str) or not instance.isdigit():
        raise RuntimeError("Invalid owned Flatpak identity")
    rows=subprocess.check_output(["flatpak","ps","--columns=instance,pid,application"],
                                 text=True,timeout=5)
    matches=[int(c[1]) for l in rows.splitlines() if len(c:=l.split())==3
             and c[0]==instance and c[1].isdigit() and c[2]=="org.vinegarhq.Sober"]
    if len(matches)!=1:
        raise RuntimeError("Private Flatpak PID was not confirmed")
    return matches[0]


def _atomic_private_json(directory,name,data):
    # mkstemp creates an owner-only file. The record appears only after a
    # complete write and atomic same-directory rename; never include env/argv.
    fd,tmp=tempfile.mkstemp(dir=directory,prefix=".ownership-")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(data,f,indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,Path(directory)/name)
    finally:
        Path(tmp).unlink(missing_ok=True)


def record_private_run(directory,session,runtime,display,instance):
    """Called only after the harness independently links this exact instance."""
    uid=os.geteuid()
    directory,runtime=Path(directory),Path(runtime)
    address=session.address
    private=address.parent
    if (private.parent!=runtime or not private.name.startswith("bee-") or
            address.name!="game.sock" or not re.fullmatch(r"wayland-[0-9]+",display)):
        raise RuntimeError("Unexpected private runtime identity")
    _file_identity(directory,stat.S_ISDIR,uid)
    if directory.stat().st_mode&0o077 or private.lstat().st_mode&0o077:
        raise RuntimeError("Private evidence directory is not owner-only")
    dir_id=_file_identity(private,stat.S_ISDIR,uid)
    game_socket=_file_identity(address,stat.S_ISSOCK,uid)
    wayland_socket=_file_identity(runtime/display,stat.S_ISSOCK,uid)
    marker=_file_identity(private/"one-cycle.log",stat.S_ISREG,uid)
    app=_proc_identity(_flatpak_pid(instance),uid)
    head=_proc_identity(os.getpid(),uid)
    children=[_proc_identity(p.pid,uid) for p in session.jobs]
    boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    if not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",boot):
        raise RuntimeError("Host boot identity could not be confirmed")
    if (_file_identity(private,stat.S_ISDIR,uid)!=dir_id or
            _file_identity(address,stat.S_ISSOCK,uid)!=game_socket or
            _file_identity(runtime/display,stat.S_ISSOCK,uid)!=wayland_socket or
            _file_identity(private/"one-cycle.log",stat.S_ISREG,uid)!=marker or
            _proc_identity(app["pid"],uid)!=app):
        raise RuntimeError("Private ownership changed during verification")
    # A process record is historical evidence, not authority to kill; a later
    # supervisor has to recheck all live identities/parentage independently.
    _atomic_private_json(directory,"private-run-ownership.json",{
        "schema":"nectar-private-run-ownership-v1",
        "boot_epoch":boot,
        "harness":head,
        "flatpak":{"instance":instance,**app},
        "started_children":children,
        "private":{"runtime_child":private.name,"display_name":display,
                   "directory":dir_id,"input_socket":game_socket,
                   "display_socket":wayland_socket,"log_marker":marker},
        "notes":"Snapshot only; does not authorize cleanup by name. A hard kill or no-signal disconnect cannot invoke Python cleanup.",
    })
