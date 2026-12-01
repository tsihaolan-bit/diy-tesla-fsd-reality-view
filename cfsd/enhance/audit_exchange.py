"""Replay all three modes, check each exported byte hash and call B's pinned validator."""
import argparse
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
import numpy as np
from PIL import Image

from .d_export import convert, digest
from .frames import asset, read_json, write_json


def totals(values):
    return dict(n=len(values), first=values[0], median=float(np.median(values)),
                max=max(values)) if values else None


def audit(build, output, views, published=None):
    from cfsd.sensors.results import validate_c_view
    runs = {}
    with TemporaryDirectory() as tmp:
        for mode in ("off", "mock", "timeout"):
            start = perf_counter()
            root = Path(tmp)/mode
            index = convert(build, root, mode=mode, views=views)
            elapsed = perf_counter()-start
            rows = []
            for row in index["views"]:
                path = root/row["view"]
                valid = validate_c_view(path)
                view = read_json(path)
                geometry = read_json(path.parent/"geometry.json")
                snapshot = build/row["source_path"]
                dv = read_json(snapshot/"source.json")["views"][row["view_type"]]
                hashes = {}
                for outname, dname in (("rgb_path","rgb"), ("depth_path","depth"), ("support_path","support"),
                                       ("confirmed_at_snapshot_path","confirmed_at_snapshot"), ("dynamic_path","dynamic")):
                    if dv.get(dname):
                        out = asset(path.parent, geometry[outname])
                        hashes[dname] = digest(out)
                        assert hashes[dname] == digest(asset(snapshot,dv[dname]))
                with Image.open(root/row["difference"]) as im:
                    changed = int(np.any(np.asarray(im) != 0, axis=-1).sum())
                assert changed == valid["ai_repair_pixels"] + valid["ai_completion_pixels"]
                if mode != "mock":
                    assert changed == 0 and not view["enhanced_rgb"]
                if mode == "timeout" and row["reason"] == "deadline_expired":
                    assert row["job"]["status"] == "invalidated" and row["deadline_wait_ms"] >= 5
                if mode == "mock" and published:
                    ref = published/row["view"]
                    original = read_json(ref)
                    assert view["snapshot_id"] == original["snapshot_id"] and view["reason"] == original["reason"]
                    for k in [view["enhanced_rgb"], *view["pixel_masks"].values()]:
                        if k:
                            assert digest(ref.parent/k) == digest(path.parent/k)
                rows.append(dict(snapshot=row["snapshot_id"], projection=row["view_type"], reason=row["reason"],
                                 job=row["job"], display_ms=row["display_ms"], reproject_ms=row["reproject_ms"],
                                 deadline_wait_ms=row["deadline_wait_ms"], sha256=hashes, regions=row["regions"],
                                 b_repair=valid["ai_repair_pixels"], b_completion=valid["ai_completion_pixels"]))
            runs[mode] = dict(build_sha256=index["build_sha256"], package_and_io_seconds=elapsed,
                              count=len(rows), reasons=dict(Counter(row["reason"] for row in rows)),
                              queue_ms=totals([r["job"]["queue_wait_ms"] for r in rows if "queue_wait_ms" in r["job"]]),
                              compute_ms=totals([r["job"]["compute_ms"] for r in rows if "compute_ms" in r["job"]]),
                              reproject_ms=totals([r["reproject_ms"] for r in rows]),
                              display_ms=totals([r["display_ms"] for r in rows]),
                              deadline_wait_ms=totals([r["deadline_wait_ms"] for r in rows if r["deadline_wait_ms"] is not None]),
                              rows=rows)
    assert len({r["build_sha256"] for r in runs.values()}) == 1
    write_json(output,runs)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("build", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--views", nargs="+", default=["follow","side","bev"])
    p.add_argument("--published", type=Path)
    audit(**vars(p.parse_args()))
