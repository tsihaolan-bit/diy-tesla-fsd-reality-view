"""Stage a D web bundle and matching C layers for the unmodified E v0.1 observer."""
import argparse
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from .d_export import digest
from .frames import asset, mask_image, read_json, write_json


def make_library(d_root, package, output, view_type="follow"):
    from cfsd.viewer.catalog import Library, d_scene
    index = read_json(package/"index.json")
    if index.get("schema_version") != "diy-c-index/2":
        raise ValueError("expected diy-c-index/2")
    scene = d_scene(d_root)
    rows = {r["snapshot_id"]: r for r in scene["snapshots"]}
    scene["snapshots"] = []
    if output.exists():
        raise ValueError("choose a new E library output")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        root = Path(tmp)/"library"
        root.mkdir()
        for entry in index["views"]:
            if entry["view_type"] != view_type:
                continue
            record = rows[entry["snapshot_id"]]
            snapshot = asset(d_root/"build", entry["source_path"])
            dp = read_json(snapshot/"source.json")
            vp = asset(package, entry["view"])
            cv = read_json(vp)
            if (cv["snapshot_id"] != dp["snapshot_id"] or cv["scene_id"] != scene["scene_id"]
                    or cv["observation_cutoff_ns"] != dp["observation_cutoff_ns"]
                    or cv["observed_until_ns"] != dp["observed_until_ns"]):
                raise ValueError("C/D identity or observation mismatch")
            gp = asset(vp.parent, cv["geometry"])
            geometry = read_json(gp)
            if geometry.get("view_type") != view_type:
                raise ValueError("C/E fixed projection mismatch")
            for c, d in (("rgb_path","rgb"), ("depth_path","depth"), ("support_path","support"),
                         ("confirmed_at_snapshot_path","confirmed_at_snapshot")):
                if digest(asset(gp.parent, geometry[c])) != digest(asset(snapshot, dp["views"][view_type][d])):
                    raise ValueError("C/D geometry content mismatch")
            bundle = asset(d_root, record["bundle"])
            target = root/f"s{len(scene['snapshots']):05}"
            target.mkdir()
            shutil.copytree(bundle, target/"web")
            record["bundle"] = (target/"web").relative_to(root).as_posix()
            shutil.copyfile(asset(gp.parent, geometry["support_path"]), target/"support.png")
            prefix = target.relative_to(root).as_posix()
            for i, photo in enumerate(record.get("camera_photos", [])):
                original_path = Path(photo["file"]).resolve()
                if not original_path.is_relative_to(d_root.resolve()):
                    raise ValueError("E original is outside D export")
                photo_path = target / f"original-{i}.png"
                with Image.open(original_path) as im:
                    im.convert("RGB").save(photo_path)
                photo["file"] = photo_path.relative_to(root).as_posix()
            mask = dict(path=prefix+"/support.png", polarity="white_observed")
            record["layers"] = {"geometry": {"masks": {view_type: mask}}}
            if cv["enhanced_rgb"]:
                with Image.open(asset(vp.parent, cv["enhanced_rgb"])) as im:
                    enhanced = np.array(im)
                with Image.open(asset(gp.parent, geometry["rgb_path"])) as im:
                    original = np.array(im)
                for kind, name in cv["pixel_masks"].items():
                    selected = mask_image(asset(vp.parent, name)) != 0
                    Image.fromarray(np.where(selected[..., None], enhanced, original)).save(target/(kind+".png"))
                    record["layers"][kind] = dict(media={"path": f"{prefix}/{kind}.png"}, mask=mask,
                                                  observed_until_ns=cv["observed_until_ns"],
                                                  clock_domain=cv["clock_domain"], completed_at_ns=cv["completed_at_ns"],
                                                  completion_clock_domain=cv["completion_clock_domain"])
            scene["snapshots"].append(record)
        scene["title"] = f"D geometry / C {index['mode']} / {view_type}"
        write_json(root/"library.json", dict(schema_version="0.1", scenes=[scene]))
        Library(manifest=root/"library.json")
        root.rename(output)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("d_root", "package", "output"):
        p.add_argument(name, type=Path)
    p.add_argument("--view", choices=("follow", "side", "bev"), default="follow")
    a = p.parse_args()
    make_library(a.d_root, a.package, a.output, a.view)
