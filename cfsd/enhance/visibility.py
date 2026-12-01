"""Inventory unenhanced C geometry and its observation support on each fixed grid."""
import argparse
from pathlib import Path

import numpy as np

from .d_export import digest
from .frames import asset, load_frame, mask_image, read_json, write_json


def inventory(package):
    package = package.resolve()
    index = read_json(package / "index.json")
    if index["schema_version"] != "diy-c-index/2":
        raise ValueError("expected diy-c-index/2")
    rows = []
    seen = set()
    for item in index["views"]:
        view = asset(package, item["view"])
        geometry = asset(view.parent, read_json(view)["geometry"])
        meta = read_json(geometry)
        frame = load_frame(geometry)
        key = (frame.snapshot, meta["view_type"])
        if (key in seen or key != (item["snapshot_id"], item["view_type"])
                or frame.scene != index["scene_id"]):
            raise ValueError("duplicate or mismatched view")
        seen.add(key)
        support = frame.support > 0
        confirmed_path = asset(geometry.parent, meta["confirmed_at_snapshot_path"])
        confirmed = mask_image(confirmed_path) > 0
        if (confirmed.shape != support.shape or np.any(confirmed & ~support)
                or not np.isfinite(frame.depth).all() or np.any(frame.depth[~support] != 0)):
            raise ValueError("inconsistent confirmation, support or depth")
        files = {"geometry": geometry, "rgb": asset(geometry.parent, meta["rgb_path"]),
                 "depth": asset(geometry.parent, meta["depth_path"]),
                 "support": asset(geometry.parent, meta["support_path"]), "confirmed": confirmed_path}
        rows.append(dict(snapshot_id=frame.snapshot, view=meta["view_type"], d_snapshot=item["source_path"],
                         cutoff_ns=str(frame.cutoff), clock=frame.clock, pixels=support.size,
                         supported=int(support.sum()), coverage=float(support.mean()),
                         unknown=int((~support).sum()), confirmed=int(confirmed.sum()),
                         layers={k: dict(path=v.relative_to(package).as_posix(), sha256=digest(v))
                                 for k, v in files.items()}))
    return dict(schema="diy-c-visibility/1", scene=index["scene_id"], enhancement="off",
                package_index_sha256=digest(package / "index.json"), views=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    write_json(args.output, inventory(args.package))
