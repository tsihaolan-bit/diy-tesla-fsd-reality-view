"""Compare same-time WebGL readbacks; create a compact licensed review sheet."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


def load_png(folder, label):
    return np.asarray(Image.open(folder / f"{label}.png").convert("RGB"), dtype=np.int16)


def compare(folder):
    audit = json.loads((folder / "audit.json").read_bytes())
    rows = []
    for entry in audit["rows"]:
        label, i = entry["label"], entry["input"]
        ref = audit["rows"][i]
        assert ref["label"] == f"single-{i}"
        assert entry["snapshot"] == ref["snapshot"] and entry["selected"]["frame_id"] == ref["selected"]["frame_id"]
        assert np.allclose(entry["camera_world"], ref["camera_world"], atol=1e-8, rtol=0)
        assert entry["projection"] == ref["projection"]
        visible = load_png(folder, label)
        delta = np.abs(visible - load_png(folder, ref["label"]))
        off = load_png(folder, label + "-off")
        assert entry["png_sha256"] == hashlib.sha256((folder / f"{label}.png").read_bytes()).hexdigest()
        dynamic_pixels = 0
        if entry.get("object_splats"):
            dynamic_pixels = int(np.any(np.abs(visible - load_png(folder, label + "-static")) > 1, axis=2).sum())
        rows.append({"dynamic_pixels": dynamic_pixels, "label": label, "snapshot": entry["snapshot"],
                     "different_rgb_pixels": int(np.any(delta != 0, axis=2).sum()),
                     "max_channel_difference": int(delta.max()), "mean_abs_channel_difference": float(delta.mean()),
                     "spark_pixels": int(np.any(np.abs(visible - off) > 1, axis=2).sum())})
    assert all(r["spark_pixels"] > 0 for r in rows)
    return audit, rows


def sheet(folder, audit, output, after):
    # All geometry panels use the same crop, selected from the union of visible
    # geometry across the two runs. Raw images and camera matrices stay in audit.json.
    paths = [(folder, "single"), (after or folder, "single" if after else "switch")]
    mask = None
    for path, key in paths:
        for i in range(3):
            img = load_png(path, f"{key}-{i}")
            off = load_png(path, f"{key}-{i}-off")
            visible = np.any(np.abs(img - off) > 1, axis=2)
            mask = visible if mask is None else mask | visible
    ys, xs = np.nonzero(mask)
    h, w = mask.shape
    crop = (max(0, xs.min()-4), max(0, ys.min()-4), min(w, xs.max()+5), min(h, ys.max()+5))
    cellw, cellh = 375, 144
    out = Image.new("RGB", (3 * cellw, 3 * (cellh+22)+25), "#131922")
    d = ImageDraw.Draw(out)
    for j, text in enumerate(("Source exposure", "Original map / isolated", "Corrected map / isolated" if after else "Same map / switched")):
        d.text((j * cellw + 6, 4), text, fill="white")
    for i, src in enumerate(audit["inputs"]):
        y = 22 + i * (cellh+22)
        items = [Image.open(folder / f"source-{i}.png")]
        items += [Image.open(path / f"{name}-{i}.png").crop(crop) for path, name in paths]
        for j, im in enumerate(items):
            im.thumbnail((cellw-4, cellh), Image.Resampling.LANCZOS)
            out.paste(im, (j*cellw+(cellw-im.width)//2, y+(cellh-im.height)//2))
        d.text((6, y+cellh), f'{src["source_id"]}   {src["cutoff_ns"]} ns', fill="white")
    out.save(output, quality=93)
    return [int(x) for x in crop]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--after", type=Path, help="Optional rerun on the corrected D export")
    args = parser.parse_args()
    audit, result = compare(args.folder)
    comparisons = {"same_spz": result}
    if args.after:
        updated, checked = compare(args.after)
        assert updated["pose"] == audit["pose"]
        comparisons["corrected_same_spz"] = checked
        diffs = []
        for i, (s, t) in enumerate(zip(audit["inputs"], updated["inputs"], strict=True)):
            assert s["source_sha256"] == t["source_sha256"] and s["cutoff_ns"] == t["cutoff_ns"]
            for key in ("camera_world", "projection", "ego_pose"):
                assert np.allclose(audit["rows"][i][key], updated["rows"][i][key], atol=1e-8, rtol=0)
            delta = np.abs(load_png(args.folder, f"single-{i}") - load_png(args.after, f"single-{i}"))
            diffs.append({"source_id": s["source_id"], "before": s["spz_sha256"], "after": t["spz_sha256"],
                          "rgb_pixels_changed": int(np.any(delta != 0, axis=2).sum())})
        comparisons["before_after"] = diffs
    crop = sheet(args.folder, audit, args.out.with_suffix(".jpg"), args.after)
    comparisons["review_sheet_crop_xyxy"] = crop
    args.out.with_suffix(".json").write_text(json.dumps(comparisons, indent=2) + "\n")


if __name__ == "__main__":
    main()
