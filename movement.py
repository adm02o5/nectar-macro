"""Общий цикл удержания клавиш. Физическую клавиатуру не захватываем."""
from contextlib import closing
import select
import threading
import time
from types import SimpleNamespace
k = SimpleNamespace(EV_KEY=1, BTN_LEFT=256, KEY_SPACE=32, KEY_COMMA=0xBC, KEY_DOT=0xBE, KEY_LEFTSHIFT=0xA0, KEY_ESC=27, KEY_ENTER=13, **{"KEY_"+n:ord(n) for n in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"})


class Controls:
    def release(self):
        with self.lock:
            for device, code in list(self.down):
                device.write(k.EV_KEY, code, 0)
                device.syn()
                self.down.remove((device, code))

    def stop(self):
        with self.lock:
            self.done = True
            self.active.set()
            self.release()

    def pause(self):
        with self.lock:
            if not self.done:
                self.active.clear()
                self.release()

    def close(self):
        self.stop()
        self.worker.join(1)

    def wait(self):
        self.active.wait()
        if self.done:
            raise SystemExit

    def hold(self, names, seconds, click=False):
        self.sequence([(names,seconds)],click=click)

    def sequence(self, steps, click=False):
        """Retain keys common to adjacent phases, e.g. a jump while walking."""
        try:
            for names,seconds in steps:
                self._segment(names,seconds,click)
        finally:
            self.release()

    def _segment(self, names, seconds, click):
        wanted = {(self.keys, getattr(k, "KEY_" + n)) for n in names.split()}
        elapsed = 0
        while elapsed < seconds:
            self.wait()
            with self.lock:
                if self.done or not self.active.is_set():
                    continue
                target = wanted.copy()
                if click and elapsed % .16 < .07:
                    target.add((self.mouse, k.BTN_LEFT))
                for pair in target ^ self.down:
                    device, code = pair
                    device.write(k.EV_KEY, code, int(pair in target))
                    self.down.symmetric_difference_update({pair})
                    device.syn()
            start = time.monotonic()
            time.sleep(min(.012, seconds - elapsed))
            elapsed += time.monotonic() - start
