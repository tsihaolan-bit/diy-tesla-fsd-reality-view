"""Join C evaluation overlays with the read-only E catalog, then draw three fixed comparison sheets."""
import argparse
from pathlib import Path

from PIL import Image, ImageDraw

from .d_export import digest
from .frames import asset, read_json, write_json


def review(d_root, rig, package, reference, comparison, output):
    from cfsd.viewer.catalog import Library

    lib = Library(d_export=d_root, b_capture=rig)
    replay = lib.scenes[0]["sensor_replay"]
    timeline = {tick["cutoff_ns"]: tick for tick in replay["ticks"]}
    snaps = {s["snapshot_id"]: s for s in lib.scenes[0]["snapshots"]}
    rows = read_json(comparison/"index.json")["views"]
    output.mkdir(parents=True, exist_ok=False)
    joined = []
    for row in rows:
        snap = snaps[row["snapshot_id"]]
        if (snap["observed"]["ns"], snap["observed"]["clock_domain"]) != (row["cutoff_ns"], row["clock"]):
            raise ValueError("E observation clock differs")
        if timeline[row["cutoff_ns"]]["geometry_id"] != row["snapshot_id"]:
            raise ValueError("E synchronized replay selected a different geometry")
        mask = snap["layers"]["geometry"]["masks"][row["view"]]
        key = mask["url"].rsplit("/", 1)[1]
        if mask["polarity"] != "white_observed" or digest(lib.layer_assets[key]) != row["layers"]["support"]["sha256"]:
            raise ValueError("E/C support differs")
        if {c["frame_id"] for c in snap["cameras"]} != {p["frame_id"] for p in row["originals"] if p["available"]}:
            raise ValueError("E/D originals differ")
        assets = {}
        for name, path in row.get("evaluation_layers", {}).items():
            media = lib.media(comparison, dict(path=path))
            if media["status"] != "available":
                raise ValueError(f"E did not resolve {path}")
            resolved = lib.layer_assets[media["url"].rsplit("/",1)[1]]
            assets[name] = digest(resolved)
        joined.append(dict(snapshot=row["snapshot_id"], view=row["view"], e_source_frames=len(snap["source_frames"]),
                           original_ids=[c["frame_id"] for c in snap["cameras"]], overlay_sha256=assets))
    write_json(output/"e-catalog.json", dict(ticks=len(timeline), grouped=replay["grouped"],
               input_sha256=replay["input_sha256"], originals=len(replay["originals"]), views=joined))

    # Three fixed review instants specified for B's second-round route.
    if read_json(reference/"index.json")["capture_sha256"] != "946994f2b19c72543145f22648227f544e35116b1579005abac193338c6d861b":
        return
    phases = {"s00000":"straight", "s00100":"turn", "s00200":"after occlusion",
              "s00124":"turn", "s00292":"after occlusion"}
    for slot, phase in phases.items():
        selected = [r for r in rows if r["d_snapshot"] == slot and r["status"] == "scored"]
        if not selected:
            continue
        names = ["Source photo", "Geometry", "Held-out RGB", "Supported", "Unknown", "Boundary", "Revealed"]
        scale = (128, 80)
        sheet = Image.new("RGB", (len(names)*134 + 8, 52 + 106*len(selected)), "#181c20")
        draw = ImageDraw.Draw(sheet)
        draw.text((8,5), f"{slot}  |  {phase}  |  geometry enhancement off", fill="white")
        for i, name in enumerate(names):
            draw.text((8+i*134, 28), name, fill="#d1d9df")
        for j, r in enumerate(selected):
            orig = next((p for p in r["originals"] if p["available"]), None)
            paths = [asset(d_root/"build"/slot, orig["path"]) if orig else None,
                     asset(package, r["layers"]["rgb"]["path"]), asset(reference, r["reference"]["rgb"]),
                     asset(package, r["layers"]["support"]["path"]), asset(comparison, r["evaluation_layers"]["unknown"]),
                     asset(comparison, r["evaluation_layers"]["boundary"])]
            paths.append(asset(comparison, r["evaluation_layers"]["revealed"]) if r["newly_revealed"] else None)
            for i, path in enumerate(paths):
                if path:
                    with Image.open(path) as im:
                        sheet.paste(im.convert("RGB").resize(scale, Image.Resampling.NEAREST), (8+i*134, 50+j*106))
            draw.text((8,132+j*106), f"{orig['frame_id'] if orig else 'unavailable'}   |   fixed view: {r['view']}", fill="white")
        sheet.save(output/f"{slot}.png")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("d_root","rig","package","reference","comparison","output"):
        p.add_argument(name,type=Path)
    review(**vars(p.parse_args()))
