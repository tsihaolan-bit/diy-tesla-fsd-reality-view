"""Bounded latest-pending keyframe worker and nonblocking geometry-first presentation."""
from dataclasses import dataclass
from threading import Condition, Event, Thread
from time import monotonic_ns, time_ns

import numpy as np

from .imaging import correspond, mock


class Ticket:
    def __init__(self):
        self.done = Event()
        self.result = None

    def finish(self, status, **details):
        self.result = dict(status=status, **details)
        self.done.set()
        return self

    def wait(self, timeout=None):
        if not self.done.wait(timeout):
            raise TimeoutError("keyframe still in flight")
        return self.result


@dataclass(frozen=True)
class Key:
    frame: object
    rgb: np.ndarray
    submitted: int
    completed: int
    timings: dict


@dataclass
class View:
    rgb: np.ndarray
    repair: np.ndarray
    completion: np.ndarray
    reason: str
    key: Key | None = None
    reproject_ms: float = 0.0


def raw(frame, reason):
    empty = np.zeros(frame.depth.shape, dtype=bool)
    return View(frame.rgb, empty, empty, reason)


class Enhancer:
    def __init__(self, scope, backend=mock, *, enabled=True, max_age=0.25, residency=2.0):
        if not (np.isfinite(max_age) and max_age >= 0 and np.isfinite(residency) and residency > 0):
            raise ValueError("invalid key lifetime")
        self.backend = backend
        self.max_age = max_age
        self.residency_ns = round(residency * 1e9)
        self.cv = Condition()
        self.closed = False
        self.pending = None
        self.epoch = 0
        self.reset(scope, enabled=enabled)
        self.thread = Thread(target=self._work, name="enhance-keyframe", daemon=True)
        self.thread.start()

    def reset(self, scope, *, enabled=True):
        with self.cv:
            if self.closed:
                raise RuntimeError("worker closed")
            self.epoch += 1
            self.scope, self.enabled = tuple(scope), enabled
            self.latest_seq, self.last_view_seq = -1, -1
            self.key, self.reason = None, "no_key"
            if self.pending:
                self.pending[-1].finish("invalidated")
                self.pending = None

    def submit(self, frame):
        ticket = Ticket()
        with self.cv:
            if self.closed:
                return ticket.finish("closed")
            if frame.scope != self.scope:
                return ticket.finish("scope_mismatch")
            if not self.enabled:
                return ticket.finish("disabled")
            if frame.seq <= self.latest_seq:
                return ticket.finish("out_of_order")
            self.latest_seq = frame.seq
            if self.pending:
                self.pending[-1].finish("superseded")
            self.pending = self.epoch, frame, monotonic_ns(), ticket
            self.cv.notify()
        return ticket

    def _work(self):
        while True:
            with self.cv:
                self.cv.wait_for(lambda: self.closed or self.pending is not None)
                if self.closed:
                    return
                epoch, frame, submitted, ticket = self.pending
                self.pending = None
            start = monotonic_ns()
            error = None
            try:
                predicted = self.backend(frame)
                if predicted.shape != frame.rgb.shape or predicted.dtype != np.uint8:
                    raise ValueError("backend must return aligned RGB uint8")
                predicted = predicted.copy()
                predicted.setflags(write=False)
            except Exception as exc:
                error = f"{type(exc).__name__}: {exc}"
            end = monotonic_ns()
            timing = dict(queue_wait_ms=(start-submitted)/1e6, compute_ms=(end-start)/1e6)
            with self.cv:
                if self.closed or epoch != self.epoch:
                    ticket.finish("invalidated", **timing)
                elif error is not None:
                    self.key, self.reason = None, "backend_failed"
                    ticket.finish(self.reason, error=error, **timing)
                else:
                    self.key = Key(frame, predicted, submitted, time_ns(), timing)
                    ticket.finish("ready", **timing)

    def view(self, frame):
        with self.cv:
            if self.closed or not self.enabled:
                return raw(frame, "disabled")
            if frame.scope != self.scope:
                return raw(frame, "scope_mismatch")
            if frame.seq < self.last_view_seq:
                return raw(frame, "out_of_order_view")
            self.last_view_seq = frame.seq
            epoch, key, reason = self.epoch, self.key, self.reason
        if key is None:
            return raw(frame, reason)
        source = key.frame
        if (source.seq > frame.seq or source.observed > frame.observed or source.cutoff > frame.cutoff
                or frame.t < source.t):
            return raw(frame, "future_key")
        if frame.t - source.t > self.max_age or monotonic_ns() - key.submitted > self.residency_ns:
            return raw(frame, "expired")
        reproject_ms = 0.0
        if frame is source:
            eligible = frame.dynamic == 0
            rgb = np.where(eligible[..., None], key.rgb, frame.rgb)
        elif frame.seq == source.seq:
            return raw(frame, "ambiguous_frame")
        else:
            start = monotonic_ns()
            iy, ix, eligible = correspond(frame, source)
            reproject_ms = (monotonic_ns() - start) / 1e6
            # Blend one independently repaired key with current geometry, never a displayed frame.
            mixed = (frame.rgb.astype(np.uint16) + key.rgb[iy, ix] + 1) // 2
            rgb = np.where(eligible[..., None], mixed.astype(np.uint8), frame.rgb)
        changed = eligible & np.any(rgb != frame.rgb, axis=-1)
        if not changed.any():
            empty = raw(frame, "no_applicable_correction")
            empty.reproject_ms = reproject_ms
            return empty
        with self.cv:
            if self.closed or epoch != self.epoch or frame.seq < self.last_view_seq or self.key is not key:
                return raw(frame, "invalidated")
        return View(rgb, changed & (frame.support != 0), changed & (frame.support == 0), "enhanced", key, reproject_ms)

    def close(self):
        with self.cv:
            self.closed = True
            self.key = None
            if self.pending:
                self.pending[-1].finish("invalidated")
                self.pending = None
            self.cv.notify_all()
        self.thread.join()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
