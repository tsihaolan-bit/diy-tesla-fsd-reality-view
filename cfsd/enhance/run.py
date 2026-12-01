"""Process a single snapshot's geometry sequence. Real-time callers use Enhancer.view directly."""
import argparse
from pathlib import Path
from time import perf_counter_ns

from .exchange import export
from .frames import asset, load_frame, read_json, write_json
from .imaging import mock
from .worker import Enhancer


def run(sequence, output, *, mode="mock", key_every=3, max_age=0.25, wait=False, backend=mock, stop_on_error=False):
    if key_every < 1 or mode not in ("off", "mock", "nf", "difix"):
        raise ValueError("invalid key cadence or backend mode")
    if mode in ("nf", "difix") and backend is mock:
        raise ValueError("real modes require an explicitly configured model")
    paths = [asset(sequence.parent, entry) for entry in read_json(sequence)["frames"]]
    if not paths:
        raise ValueError("empty sequence")
    first = load_frame(paths[0])
    output.mkdir(parents=True, exist_ok=False)
    entries, tickets = [], []
    # Sequence files represent a single snapshot. A live host calls reset on a trusted scope change.
    with Enhancer(first.scope, backend, max_age=max_age, enabled=mode != "off") as worker:
        for i, path in enumerate(paths):
            frame = first if i == 0 else load_frame(path)
            if i % key_every == 0:
                ticket = worker.submit(frame)
                tickets.append((frame.frame_id, ticket))
                if wait or stop_on_error:
                    ticket.wait()
            started = perf_counter_ns()
            view = worker.view(frame)
            display_ms = (perf_counter_ns()-started)/1e6
            sub = f"{i:04}"
            export(output / sub, path, frame, view, mode)
            entries.append(dict(view=sub+"/view.json", reason=view.reason, display_ms=display_ms))
            if stop_on_error and i % key_every == 0 and ticket.result["status"] == "backend_failed":
                break
        # Drain submitted jobs for the measurement log after presentation.
        jobs = [dict(frame_id=fid, **ticket.wait()) for fid, ticket in tickets]
    result = dict(mode=mode, key_every=key_every, max_key_age_s=max_age, wait_at_keys=wait,
                  frames=entries, jobs=jobs)
    write_json(output / "sequence.json", result)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("sequence", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--mode", choices=("off", "mock"), default="mock")
    p.add_argument("--key-every", type=int, default=3)
    p.add_argument("--max-age", type=float, default=.25)
    p.add_argument("--wait-at-keys", action="store_true", help="deterministic offline comparison")
    a = p.parse_args()
    run(a.sequence, a.output, mode=a.mode, key_every=a.key_every, max_age=a.max_age, wait=a.wait_at_keys)


if __name__ == "__main__":
    main()
