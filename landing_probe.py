"""Opt-in local evidence for one landing; not a second steering input."""
import json
import os
import re
import stat
import threading
import time
from pathlib import Path

import cv2
import vision


class LandingProbe:
    """A diagnostic harness explicitly constructs this for an owned live session."""

    def __init__(self, session, output):
        from isolated import linked_games

        self.socket = Path(session.address).resolve(strict=True)
        self.runtime = Path(os.environ["XDG_RUNTIME_DIR"]).resolve(strict=True)
        self.env = dict(session.env)
        self.env.pop("WAYLAND_SOCKET", None)
        display = self.env.get("WAYLAND_DISPLAY", "")
        if (self.socket.name != "game.sock" or self.socket.parent.parent != self.runtime
                or not self.socket.parent.name.startswith("bee-")
                or not re.fullmatch(r"wayland-[0-9]+", display)
                or display == os.environ.get("WAYLAND_DISPLAY", "wayland-0")):
            raise ValueError("Landing probe needs a verified private game display")
        self.display = self.runtime / display
        self.inodes = self._identity()
        if self.inodes is None or self.socket not in linked_games():
            raise ValueError("Landing probe did not identify an owned Sober session")
        self.output = Path(output).absolute()
        self.started = time.monotonic()
        self.flight_start = None
        self.slot = None
        self._lock = threading.Lock()
        self._phases = set()
        self._created = False
        self._armed = self._landed = False

    def _identity(self):
        try:
            paths = [self.socket, self.display]
            paths_stat = [p.lstat() for p in paths]
            if any(not stat.S_ISSOCK(s.st_mode) or s.st_uid != os.getuid()
                   for s in paths_stat):
                return None
            return tuple((s.st_dev, s.st_ino) for s in paths_stat)
        except OSError:
            return None

    def matches_env(self, env):
        return (env is not None and not env.get("WAYLAND_SOCKET")
                and env.get("WAYLAND_DISPLAY") == self.display.name
                and Path(env.get("XDG_RUNTIME_DIR", self.runtime)).resolve() == self.runtime
                and self._source_is_current())

    def _source_is_current(self):
        return self.inodes is not None and self._identity() == self.inodes

    def _save(self, phase, image, detail=None):
        from navigation import coverage
        import pine
        import scene

        if not self._source_is_current() or image.shape != (1040, 1280, 3):
            return
        elapsed = time.monotonic()
        detail = detail or {}
        if "scene" in detail:
            kind, score = detail["scene"]
        else:
            kind, score = scene.predict(image)
        flowers = detail["flowers"] if "flowers" in detail else pine.flowers(image)
        scores = [float(x) for x in coverage(image, pine.NAME)]
        meta = {"phase": phase, "hive_slot": self.slot,
                "seconds_since_probe_created": round(elapsed-self.started, 3),
                "seconds_since_flight_queued": (round(elapsed-self.flight_start, 3)
                                                 if self.flight_start is not None else None),
                "scene": kind, "scene_score": round(float(score), 5),
                "flowers": bool(flowers), "coverage": scores,
                "coverage_threshold": .28,
                "used_by_guard": "accepted" in detail,
                "guard_accepted": detail.get("accepted")}
        # Terrain only: omit HUD, the left chat region, and the bottom notification area.
        crop = cv2.resize(image[345:875, 460:1216], (378, 265), interpolation=cv2.INTER_AREA)
        with self._lock:
            if phase in self._phases or len(self._phases) >= 5:
                return
            if not self._created:
                self.output.mkdir(mode=0o700)
                self._created = True
            if cv2.imwrite(str(self.output / (phase+".png")), crop):
                (self.output / (phase+".json")).write_text(json.dumps(meta, indent=2), encoding="utf-8")
                self._phases.add(phase)

    def _sample(self, phase):
        try:
            if self.matches_env(self.env):
                self._save(phase, vision.check_game(vision.capture("", self.env)))
        except TimeoutError:
            raise  # Preserve the caller's live-run watchdog.
        except Exception:
            # A diagnostic failure can never change route eligibility.
            pass

    def before_flight(self, slot):
        if self._armed:
            return
        self._armed = True
        self.slot = slot
        self._sample("01-pre-fire")
        self.flight_start = time.monotonic()
        try:
            timer = threading.Timer(.55, self._sample, args=("02-early-flight",))
            timer.daemon = True
            timer.start()
        except RuntimeError:
            pass

    def landing(self, image, scene_result, flowers, accepted):
        if not self._armed or self._landed:
            return
        self._landed = True
        try:
            self._save("03-guard-frame", image,
                       {"scene": scene_result, "flowers": flowers, "accepted": accepted})
            if not accepted:
                t0 = time.monotonic()
                for delay, phase in ((.3,"04-after-rejection"), (1.0,"05-later-after-rejection")):
                    time.sleep(max(0, t0+delay-time.monotonic()))
                    self._sample(phase)
        except TimeoutError:
            raise
        except Exception:
            pass
