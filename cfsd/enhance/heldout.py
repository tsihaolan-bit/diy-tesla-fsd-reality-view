"""Score fixed projection geometry against a physically separate evaluation-only dataset."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from .d_export import digest, validate_source
from .frames import asset, mask_image, read_json, write_json
from .visibility import inventory


def boundary(state, depth, labels=None):
    """Both sides of 4-connected surface/silhouette jumps; exclude unknown truth."""
    edges = np.zeros(state.shape, bool)
    for axis in (0, 1):
        s = state.swapaxes(0, axis)
        d = depth.swapaxes(0, axis)
        changed = (s[:-1] != s[1:]) | (np.abs(d[:-1] - d[1:]) > .5)
        if labels is not None:
            objects = labels.swapaxes(0, axis)
            changed |= objects[:-1] != objects[1:]
        hit = changed & (s[:-1] != 0) & (s[1:] != 0)
        out = edges.swapaxes(0, axis)
        out[:-1] |= hit
        out[1:] |= hit
    return edges


def interior(support):
    """Conservative display policy using a full 3x3 observed neighbourhood."""
    padded = np.pad(support, 1)
    return np.lib.stride_tricks.sliding_window_view(padded, (3, 3)).all(axis=(-2, -1))


def quantiles(errors):
    if not errors.size:
        return dict(median_m=None, p95_m=None)
    median, p95 = np.percentile(errors, [50, 95])
    return dict(median_m=float(median), p95_m=float(p95))


def scores(keep, state, pred, truth, edge, max_z):
    surface = state == 1
    common = keep & surface
    delta = np.abs(pred - truth)
    false_surface = keep & (state == 2) & (pred <= max_z)
    return dict(pixels=keep.size, reported=int(keep.sum()), abstained=int((~keep).sum()),
                coverage=float(keep.mean()), known_surface=int(surface.sum()), intersection=int(common.sum()),
                surface_coverage=float(common.sum()/surface.sum()) if surface.any() else None,
                missing_surface=int((surface & ~keep).sum()), known_empty=int((state == 2).sum()),
                false_surface=int(false_surface.sum()), beyond_empty_range=int((keep & (state == 2) & ~false_surface).sum()),
                truth_unknown=int((state == 0).sum()), **quantiles(delta[common]),
                boundary=dict(reference=int(edge.sum()), intersection=int((common & edge).sum()),
                              **quantiles(delta[common & edge])))


def raster(path):
    with Image.open(path) as im:
        return np.array(im)


def aligned(row, reference, truth, src, geom, shape):
    if reference is None:
        return "no_reference"
    if reference["exposure_ns"] != row["cutoff_ns"] or truth["clock"] != row["clock"]:
        return "exposure_or_clock_mismatch"
    dview = src["views"][row["view"]]
    pose = np.asarray(src["T_source_world_local"]) @ np.asarray(dview["T_world_camera"])
    shift = np.array([[1, 0, -.5], [0, 1, -.5], [0, 0, 1]])
    for a, b in [(reference["K"], geom["K"]), (reference["T_source_world_camera"], pose),
                 (geom["K"], shift @ np.asarray(dview["K"])),
                 (geom["T_cw"], np.linalg.inv(dview["T_world_camera"]))]:
        a, b = np.asarray(a), np.asarray(b)
        if a.shape != b.shape or not np.allclose(a, b, atol=1e-7, rtol=0):
            return "projection_mismatch"
    if list(shape[::-1]) != dview["size"]:
        return "grid_size_mismatch"
    return None


def compare(package, build, recording, evaluation, output):
    roots = [p.resolve() for p in (package, build, recording, evaluation, output)]
    if output.exists() or any(a.is_relative_to(b) or b.is_relative_to(a)
                              for i, a in enumerate(roots) for b in roots[i+1:]):
        raise ValueError("use separate input trees and a new output directory")
    inv = inventory(package)
    cap = read_json(recording / "capture.json")
    truth = read_json(evaluation / "index.json")
    idx = read_json(build / "index.json")
    if (truth["schema"] != "diy-c-evaluation/1" or truth["depth"] != "optical_z_m"
            or truth["pixel_center"] != "integer" or not np.isfinite(truth["max_z_m"]) or truth["max_z_m"] <= 0
            or truth["capture_sha256"] != digest(recording / "capture.json")
            or truth["source"] != cap["source"]
            or cap["snapshot_id"] != truth["recording_id"] or cap["clock_domain"] != idx["clock_domain"]
            or not (truth["scene"] == cap["scene_id"] == inv["scene"] == idx["scene_id"])):
        raise ValueError("dataset identity, units or source clock mismatch")
    refs = {(r["snapshot_id"], r["view"]): r for r in truth["views"]}
    if len(refs) != len(truth["views"]):
        raise ValueError("duplicate evaluation grid")
    ledger = {f["frame_id"]: f for f in cap["frames"]}
    if len(ledger) != len(cap["frames"]):
        raise ValueError("duplicate mapping exposure")
    if truth["source"] == "isaac" and not all(isinstance(truth.get(k), str) and truth[k].strip()
                                               for k in ("bag_sha256", "isaac_version", "provenance")):
        raise ValueError("Isaac evaluation requires bag identity, version and provenance")
    cameras = set(read_json(recording / "calibration.json")["camera_order"])
    if (any(r["camera_id"] in cameras or r["frame_id"] in ledger for r in refs.values())
            or any(f["camera_id"] not in cameras for f in ledger.values())):
        raise ValueError("held-out identity overlaps mapping inputs")
    snapshots = {s["snapshot_id"]: s for s in idx["snapshots"]}
    results = []
    previous = {}
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "comparison"
        stage.mkdir()
        for row in inv["views"]:
            sid, kind = row["snapshot_id"], row["view"]
            snap = snapshots[sid]
            folder = asset(build, snap["path"])
            src = read_json(folder / "source.json")
            ids = validate_source(idx, snap, src)
            paths = {k: asset(package, v["path"]) for k, v in row["layers"].items()}
            g = read_json(paths["geometry"])
            if (ids != g["source_frame_ids"] or src["observation_cutoff_ns"] != row["cutoff_ns"]
                    or src["clock_domain"] != row["clock"] or src["input_snapshot_id"] != cap["snapshot_id"]):
                raise ValueError("C/D source identity mismatch")
            for f in src["source_frames"]:
                observed = ledger[f["frame_id"]]
                if (observed["camera_id"], observed["timestamp_ns"]) != (f["camera_id"], f["rgb_ns"]):
                    raise ValueError("unapproved source exposure")
            dview = src["views"][kind]
            for c, d in (("rgb","rgb"), ("depth","depth"), ("support","support"), ("confirmed","confirmed_at_snapshot")):
                if row["layers"][c]["sha256"] != digest(asset(folder, dview[d])):
                    raise ValueError("D/C layer hash mismatch")
            pred = np.load(paths["depth"], allow_pickle=False)
            support = mask_image(paths["support"]) != 0
            ref = refs.get((sid, kind))
            originals = [dict(camera_id=f["camera_id"], frame_id=f["frame_id"], available=f["available"],
                              path=f["path"], sha256=f.get("sha256")) for f in src["originals"]]
            item = dict(snapshot_id=sid, view=kind, cutoff_ns=row["cutoff_ns"], clock=row["clock"],
                        mapping_cameras=sorted({f["camera_id"] for f in src["source_frames"]}),
                        fusion_frames=len(ids), originals=originals,
                        d_snapshot=snap["path"], layers=row["layers"], status="qualitative")
            results.append(item)
            reason = aligned(row, ref, truth, src, g, pred.shape)
            if reason:
                item["reason"] = reason
                continue
            z = np.load(asset(evaluation, ref["depth"]), allow_pickle=False)
            state = raster(asset(evaluation, ref["state"]))
            rgb = raster(asset(evaluation, ref["rgb"]))
            objects = raster(asset(evaluation, ref["objects"])) if ref.get("objects") else None
            if (z.shape != pred.shape or state.shape != pred.shape or rgb.shape != (*pred.shape, 3)
                    or (objects is not None and objects.shape != pred.shape)):
                item["reason"] = "reference_grid_mismatch"
                continue
            max_z = truth["max_z_m"]
            if (not np.isfinite(z).all() or not np.isin(state, [0, 1, 2]).all() or (z < 0).any()
                    or not np.array_equal(z > 0, state == 1) or (z > max_z + .00051).any()):
                raise ValueError("invalid truth state or axial depth")
            edge = boundary(state, z, objects)
            strict = interior(support)
            metrics = {label: scores(keep, state, pred, z, edge, max_z) for label, keep in
                       (("all_support", support), ("interior", strict))}
            color_error = np.abs(raster(paths["rgb"]).astype(float) - rgb).mean(axis=2)
            for label, keep in (("all_support", support), ("interior", strict)):
                overlap = keep & (state == 1)
                metrics[label]["rgb_mae_8bit"] = float(color_error[overlap].mean()) if overlap.any() else None
            revealed = np.zeros_like(support)
            reveal_pair = None
            if objects is not None and truth.get("moving_label") is not None:
                old = previous.get(kind)
                if (old is not None and int(row["cutoff_ns"]) > int(old["ns"])
                        and objects.shape == old["objects"].shape
                        and np.allclose(old["pose"], ref["T_source_world_camera"], atol=1e-7, rtol=0)
                        and np.allclose(old["K"], ref["K"], atol=1e-7, rtol=0)):
                    moving = truth["moving_label"]
                    revealed = (old["objects"] == moving) & (objects != moving) & (state == 1) & (z > old["z"] + .05)
                    reveal_pair = dict(previous_snapshot=old["snapshot"], pixels=int(revealed.sum()),
                                       supported=int((revealed & support).sum()),
                                       **quantiles(np.abs(pred-z)[revealed & support]))
                previous[kind] = dict(ns=row["cutoff_ns"], pose=ref["T_source_world_camera"], K=ref["K"],
                                      objects=objects, z=z, snapshot=sid)
            dropped = support & ~strict & (state == 1)
            delta = np.abs(pred - z)
            witness = None
            if dropped.any():
                y, x = np.unravel_index(np.argmax(np.where(dropped, delta, -1)), delta.shape)
                witness = dict(x=int(x), y=int(y), predicted_m=float(pred[y,x]), truth_m=float(z[y,x]),
                               error_m=float(delta[y,x]))
            stem = f"v{len(results)-1:03}"
            masks = dict(unknown=~support, interior=strict, boundary=edge,
                         false_surface=support & (state == 2) & (pred <= max_z),
                         abstained_by_interior=support & ~strict)
            if reveal_pair is not None:
                masks["revealed"] = revealed
            maps = {}
            for name, mask in masks.items():
                path = stage / f"{stem}-{name}.png"
                Image.fromarray(mask.astype('uint8') * 255).save(path)
                maps[name] = path.name
            item.update(status="scored", reference={k: ref[k] for k in ("camera_id","frame_id","rgb","depth","state")},
                        metrics=metrics, newly_revealed=reveal_pair, dropped_witness=witness, evaluation_layers=maps)
        write_json(stage / "index.json", dict(schema="diy-c-comparison/1", enhancement="off", source=truth["source"],
                   capture_sha256=truth["capture_sha256"], evaluation_index_sha256=digest(evaluation/"index.json"),
                   package_index_sha256=inv["package_index_sha256"], views=results))
        stage.rename(output)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("package", "build", "recording", "evaluation", "output"):
        p.add_argument(name, type=Path)
    compare(**vars(p.parse_args()))
