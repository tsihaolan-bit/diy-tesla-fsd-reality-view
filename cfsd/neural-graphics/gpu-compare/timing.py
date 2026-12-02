"""Milestones excluding the union of explicitly timed heat-management intervals."""
import json
import threading
import time


class Timings:
    def __init__(self, start, path):
        self.start, self.path = start, path
        self.done, self.active, self.record = [], {}, {}
        self.lock = threading.RLock()

    def thermal_call(self, function, reason, *args, **kwargs):
        ident = threading.get_ident()
        with self.lock:
            self.active[ident] = (time.perf_counter(), reason)
        try:
            return function(*args, **kwargs)
        finally:
            with self.lock:
                begin, label = self.active.pop(ident)
                self.done.append((begin, time.perf_counter(), label))

    def sleep(self, seconds, reason):
        return self.thermal_call(time.sleep, reason, seconds)

    def event(self, name, extra=None):
        with self.lock:
            now = time.perf_counter()
            spans = self.done + [(t,now,reason) for t,reason in self.active.values()]
            end, waited = self.start, 0.
            for a,b,_ in sorted(spans):
                waited += max(0., b-max(a,end))
                end = max(end,b)
            wall = now-self.start
            self.record.update(extra or {})
            self.record[name] = wall-waited
            self.record.setdefault("milestones",{})[name] = {
                "wall_s":wall, "thermal_wait_s":waited, "net_s":wall-waited}
            self.path.write_text(json.dumps(self.record,indent=2),encoding="utf8")

    def monitor_light(self, thermal):
        for name in ("ensure_headroom","wait_cool"):
            original = getattr(thermal,name)
            def measured(*args, _original=original, _name=name, **kwargs):
                return self.thermal_call(_original, _name, *args, **kwargs)
            setattr(thermal,name,measured)
