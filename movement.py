"""Общий цикл удержания клавиш. Физическую клавиатуру не захватываем."""
from contextlib import closing
import select
import threading
import time
from evdev import ecodes as k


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

    def listen(self):
        try:
            while not self.done:
                if not select.select([self.keyboard], [], [], .1)[0]:
                    continue
                for event in self.keyboard.read():
                    if event.type != k.EV_KEY or event.value != 1:
                        continue
                    with self.lock:
                        if event.code == k.KEY_F3:
                            self.stop_requested = True
                            return
                        if event.code == k.KEY_F2:
                            self.active.clear()
                            self.release()
                            print("Пауза. F1 — продолжить")
                        elif event.code == k.KEY_F1:
                            self.active.set()
        except OSError as exc:
            self.stop_reason = f"Потеря клавиатуры • {exc}"
            print(self.stop_reason)
        finally:  # Потеря клавиатуры также останавливает ввод.
            self.stop()

    def wait(self):
        self.active.wait()
        if self.done:
            raise SystemExit

    def move(self, dx, dy):
        self.wait()
        with self.lock:
            if self.active.is_set() and not self.done:
                self.mouse.write(k.EV_REL, k.REL_X, dx)
                self.mouse.write(k.EV_REL, k.REL_Y, dy)
                self.mouse.syn()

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
