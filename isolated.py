"""Private Wayland session. No host uinput or fallback to KWin."""
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import tempfile
import threading
import time
from evdev import InputDevice, ecodes as k
from contextlib import closing
from movement import Controls

ROOT = Path(__file__).resolve().parent


def read_exact(sock, size):
    data = bytearray()
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise ConnectionError("Окно игры отключено")
        data.extend(chunk)
    return bytes(data)


def connect(sock):
    # RFB 3.8, shared client. Only the private Unix socket is used.
    if read_exact(sock, 12) != b"RFB 003.008\n":
        raise ValueError("Нужен RFB 3.8")
    sock.sendall(b"RFB 003.008\n")
    if 1 not in read_exact(sock, read_exact(sock, 1)[0]):
        raise ValueError("Неверная конфигурация локального wayvnc")
    sock.sendall(b"\x01")
    if read_exact(sock, 4) != bytes(4):
        raise ConnectionError("wayvnc отказал в подключении")
    sock.sendall(b"\x01")
    init = read_exact(sock, 24)
    w, h = struct.unpack(">HH", init[:4])
    length = int.from_bytes(init[-4:], "big")
    if length > 65536 or not w or not h:
        raise ValueError("Некорректный дисплей")
    read_exact(sock, length)
    return w//2, h//2


class Remote(Controls):
    def __init__(self, path, stack, session):
        self.keyboard = stack.enter_context(closing(InputDevice(path)))
        if not {k.KEY_F1, k.KEY_F2, k.KEY_F3} <= set(self.keyboard.capabilities().get(k.EV_KEY, [])):
            raise ValueError("Выберите физическую клавиатуру с F1–F3")
        self.sock = stack.enter_context(socket.socket(socket.AF_UNIX))
        self.sock.settimeout(3)
        self.sock.connect(str(session.address))
        self.x, self.y = connect(self.sock)
        self.keys = self.mouse = self
        self.lock = threading.RLock()
        self.active = threading.Event()
        self.done = False
        self.down = set()
        self.worker = threading.Thread(target=self.listen, daemon=True)
        self.worker.start()
        stack.callback(self.close)

    def write(self, kind, code, state):
        if code == k.BTN_LEFT:
            packet = struct.pack(">BBHH", 5, state, self.x, self.y)
        else:
            symbols = {k.KEY_ESC: 0xff1b, k.KEY_ENTER: 0xff0d, k.KEY_SPACE: 32,
                       k.KEY_COMMA: 44, k.KEY_DOT: 46, k.KEY_LEFTSHIFT: 0xffe1}
            symbols.update({getattr(k, "KEY_"+c): ord(c.lower()) for c in "WASDER1234567"})
            packet = struct.pack(">BBxxI", 4, state, symbols[code])
        self.sock.sendall(packet)

    def syn(self):
        pass  # Each RFB message is complete.

    def move(self, dx, dy):
        raise NotImplementedError("В фоновом режиме курсор закреплён в центре")


class Session:
    def __init__(self):
        self.jobs = []
        self.ready = False
        self.tmp = tempfile.TemporaryDirectory(prefix="bee-", dir=os.environ["XDG_RUNTIME_DIR"])
        self.dir = Path(self.tmp.name)
        self.address = self.dir/"game.sock"
        self.log = (ROOT/"session.log").open("w")
        os.fchmod(self.log.fileno(), 0o600)

    def launch(self, argv, env):
        if argv[0] in ("sway", "wayvnc", "vncviewer") and (ROOT/"usr/bin"/argv[0]).exists():
            argv[0] = str(ROOT/"usr/bin"/argv[0])
            env = dict(env, LD_LIBRARY_PATH=str(ROOT/"usr/lib"))
        p = subprocess.Popen(argv, env=env, stdout=self.log, stderr=self.log)
        self.jobs.append(p)
        return p

    def wait_for(self, path):
        for _ in range(160):
            if any(p.poll() is not None for p in self.jobs):
                break
            if path.exists():
                return
            time.sleep(.05)
        raise RuntimeError("Сессия не запустилась. См. session.log")

    def start(self):
        running = subprocess.check_output(
            ["flatpak", "ps", "--columns=application"], text=True, timeout=5)
        if "org.vinegarhq.Sober" in running.split():
            raise RuntimeError("Закройте обычный Sober и нажмите «Начать сбор»")
        host = os.environ.copy()
        env = dict(host, WLR_BACKENDS="headless", WLR_HEADLESS_OUTPUTS="1",
                   WLR_LIBINPUT_NO_DEVICES="1", BEE_DIR=str(self.dir))
        for key in ("DISPLAY", "WAYLAND_DISPLAY", "WAYLAND_SOCKET", "SWAYSOCK", "I3SOCK"):
            env.pop(key, None)
        config = self.dir/"sway.conf"
        config.write_text("""xwayland disable
output * mode 1280x1040
default_border none
focus_follows_mouse no
exec printf '%s' "$WAYLAND_DISPLAY" > "$BEE_DIR/display.tmp" && mv "$BEE_DIR/display.tmp" "$BEE_DIR/display"
""")
        self.launch(["sway", "--unsupported-gpu", "-c", str(config)], env)
        info = self.dir/"display"
        self.wait_for(info)
        display = info.read_text().strip()
        if not display or display == host.get("WAYLAND_DISPLAY", "wayland-0"):
            raise RuntimeError("Отдельный дисплей не подтверждён")
        self.env = dict(host, WAYLAND_DISPLAY=display)
        for key in ("DISPLAY", "WAYLAND_SOCKET", "SWAYSOCK", "I3SOCK"):
            self.env.pop(key, None)
        vcfg = self.dir/"vnc.conf"
        vcfg.write_text("enable_auth=false\n")
        self.launch(["wayvnc", "-C", str(vcfg), "-S", str(self.dir/"ctl"),
                     "--unix-socket", str(self.address)], self.env)
        self.wait_for(self.address)
        self.launch_game()

    def launch_game(self):
        self.launch(["flatpak", "run", "--socket=wayland", "--nosocket=x11",
                     "--nosocket=fallback-x11", "--env=SDL_VIDEODRIVER=wayland",
                     "org.vinegarhq.Sober", "--", "roblox://experiences/start?placeId=1537690962"], self.env)
        self.ready = True

    def view(self):
        if not self.ready or any(p.poll() is not None for p in self.jobs):
            raise RuntimeError("Сессия завершилась. Перезапустите приложение, проверьте session.log")
        if getattr(self, "viewer", None) is None or self.viewer.poll() is not None:
            native = ROOT / "bee-camera"
            if native.is_file() and os.access(native, os.X_OK):
                self.viewer = self.launch([str(native), str(self.address),
                                           self.env["WAYLAND_DISPLAY"]], os.environ.copy())
                try:
                    code = self.viewer.wait(timeout=.25)
                except subprocess.TimeoutExpired:
                    code = None
                if code is None:
                    self.jobs.pop()
                    return
                self.jobs.pop()
            self.viewer = self.launch(["vncviewer", "-Shared", "-RemoteResize=0",
                                       "-PointerEventInterval=0", "-SendClipboard=0",
                                       "-AcceptClipboard=0", str(self.address)], os.environ.copy())
            self.jobs.pop()

    @staticmethod
    def stop_process(process, timeout=2):
        if process.poll() is not None:
            return
        process.terminate()
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            try:
                process.wait(timeout=timeout)
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError(f"Процесс {process.pid} не завершился после остановки") from exc

    def close_viewer(self):
        viewer = getattr(self, "viewer", None)
        if viewer is not None:
            self.stop_process(viewer, timeout=.25)
        self.viewer = None

    def shutdown(self):
        if getattr(self,"attached",False):
            self.close_viewer()
            instance = linked_games().get(self.address)
            if instance:
                subprocess.run(["flatpak","kill",instance],check=True,timeout=8)
            elif self.address.exists():
                raise RuntimeError("Не удалось подтвердить сессию. Нажмите Стоп в исходной панели.")
        self.ready = False
        self.close()

    def close(self):
        self.ready = False
        # A stuck child must not prevent unrelated children from being reaped.
        # Keep failed handles for another Stop; surface the error to the caller.
        errors = []
        try:
            try:
                self.close_viewer()
            except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
                errors.append(exc)
            for child in reversed(self.jobs[:]):
                try:
                    self.stop_process(child)
                except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
                    errors.append(exc)
                else:
                    self.jobs.remove(child)
        finally:
            try:
                self.tmp.cleanup()
            finally:
                self.log.close()
        if errors:
            raise errors[0]


def wayvnc_game_socket(args):
    """Return the local game socket from current or legacy WayVNC commands."""
    if len(args) < 2 or Path(args[0]).name != "wayvnc":
        return None
    address = args[-1]
    if address.startswith("unix:"):
        address = address[5:]
    elif len(args) < 3 or args[-2] not in ("-u", "--unix-socket"):
        return None
    path = Path(address)
    if path.is_absolute() and path.name == "game.sock" and path.parent.name.startswith("bee-"):
        return path
    return None


def linked_games():
    """Only match Sober and wayvnc launched by the same macro process."""
    games = {}
    try:
        rows = subprocess.check_output(["flatpak","ps","--columns=instance,pid,application"],
                                       text=True,timeout=4)
        for row in rows.splitlines():
            cols = row.split()
            if len(cols)!=3 or cols[2]!="org.vinegarhq.Sober" or not cols[0].isdigit():
                continue
            parent = (Path("/proc")/cols[1]/"stat").read_text().rsplit(")",1)[1].split()[1]
            if parent=="1":
                continue
            # Linux tracks children per thread. The GUI launches the game
            # from a worker, not necessarily the process leader.
            children=set()
            for listing in Path(f"/proc/{parent}/task").glob("*/children"):
                try:
                    children.update(listing.read_text().split())
                except OSError:
                    continue
            for pid in children:
                try:
                    args=Path(f"/proc/{pid}/cmdline").read_bytes().decode().strip("\0").split("\0")
                    if (address := wayvnc_game_socket(args)) is not None:
                        games[address] = cols[0]
                except (OSError,UnicodeError):
                    continue
    except (OSError,subprocess.SubprocessError):
        pass
    return games


def existing_session():
    """Подключение к уже запущенной Nectar Macro без перезапуска Sober."""
    runtime = Path(os.environ["XDG_RUNTIME_DIR"])
    paths = [p for p in runtime.glob("bee-*/display")
             if p.parent.stat().st_uid == os.getuid() and (p.parent/"game.sock").is_socket()]
    if paths:
        games = linked_games()
        paths = [p for p in paths if p.with_name("game.sock") in games]
    if len(paths) != 1:
        return None
    display = paths[0].read_text().strip()
    if not display.startswith("wayland-") or not display[8:].isdigit():
        return None
    if display == os.environ.get("WAYLAND_DISPLAY","wayland-0") or not (runtime/display).is_socket():
        return None
    session = Session.__new__(Session)
    session.address = paths[0].parent/"game.sock"
    session.env = dict(os.environ, WAYLAND_DISPLAY=display)
    session.env.pop("WAYLAND_SOCKET", None)
    session.ready = True
    session.jobs = []
    session.attached = True
    session.log = (ROOT/"session.log").open("a")
    session.close = lambda: (session.close_viewer(), session.log.close())
    return session
