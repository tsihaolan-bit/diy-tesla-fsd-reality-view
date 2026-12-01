import argparse
import hashlib
import json
from pathlib import Path
import resource
import time
import numpy as np
from cfsd.geometry.session import apply
from viewer_input import ViewerInput

parser = argparse.ArgumentParser(description="Verify arriving B chunks and commit eligible D packets")
parser.add_argument("feed", type=Path)
parser.add_argument("target", type=Path)
parser.add_argument("--viewer-input", type=Path)
args = parser.parse_args()
feed, target = args.feed, args.target
viewer = ViewerInput(args.viewer_input) if args.viewer_input else None


def commit(packet):
    if viewer:
        viewer.ingest(packet)
    return apply(target, packet)


first_snapshot = None
received = offset = retries = duplicate = 0
pending = {}
statuses = {}
lateness = []
pause_after = time.monotonic() + 65
while True:
    log = feed / "receipts.jsonl"
    if time.monotonic() > pause_after:
        raise TimeoutError("feed did not conclude in 65 seconds")
    if log.exists():
        with log.open() as f:
            f.seek(offset)
            for line in f:
                row = json.loads(line)
                received += 1
                read_ns = time.monotonic_ns()
                scheduled, actual = (int(row[k]) for k in ("scheduled_monotonic_ns", "received_monotonic_ns"))
                assert scheduled <= actual <= read_ns
                lateness.append(actual - scheduled)
                manifest = feed / row["path"]
                assert hashlib.sha256(manifest.read_bytes()).hexdigest() == row["chunk_sha256"]
                chunk = json.loads(manifest.read_bytes())
                for relative, digest in chunk["assets_sha256"].items():
                    assert hashlib.sha256((manifest.parent / relative).read_bytes()).hexdigest() == digest
                assert all("evaluation" not in name for name in chunk["source_frame_ids"])
                if chunk["d_geometry_packet"] is None:
                    continue
                packet = manifest.parent / chunk["d_geometry_packet"]
                d = json.loads(packet.read_bytes())
                observed = json.loads((packet.parent / "capture.json").read_bytes())
                for frame, orig in zip(d["frames"], observed["frames"]):
                    p = np.asarray(d["header"]["T_source_world_local"]) @ frame["T_we"] @ frame["T_ego_camera"]
                    assert np.allclose(p[:3,3], orig["camera_origin_source_world_m"], atol=1e-9, rtol=0)
                num = d["sequence"]
                if num > len(statuses):
                    pending[num] = packet
                    try:
                        apply(target, packet)
                    except ValueError as exc:
                        assert f"retry after missing sequence {len(statuses)}" in str(exc), str(exc)
                        retries += 1
                    else:
                        raise RuntimeError("D committed a future packet")
                    continue
                result = commit(packet) if num not in statuses else apply(target, packet)
                if num in statuses:
                    assert result["status"] == "duplicate"
                    duplicate += 1
                    continue
                statuses[num] = result
                if first_snapshot is None:
                    first_snapshot = (time.monotonic_ns() - int(json.loads((feed / "feed.json").read_bytes())["replay_start_monotonic_ns"]))/1e6
                while len(statuses) in pending:
                    num = len(statuses)
                    statuses[num] = commit(pending.pop(num))
            offset = f.tell()
    if (feed/"complete.json").exists() and received == json.loads((feed/"complete.json").read_bytes())["delivery_count"]:
        break
    time.sleep(.01)
assert not pending
first = target / "web/s00000/static.spz"
latest = json.loads((target/"latest"/"batch.json").read_bytes())
print(json.dumps(dict(received=received, applied=len(statuses), retries=retries, duplicate=duplicate,
    elapsed_until_first_d_ms=first_snapshot, publisher_late_p50_ms=float(np.median(lateness))/1e6,
    publisher_late_p95_ms=float(np.percentile(lateness,95))/1e6, publisher_late_max_ms=max(lateness)/1e6,
    peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, latest=latest,
    d_first_spz_sha256=hashlib.sha256(first.read_bytes()).hexdigest()), ensure_ascii=False))
