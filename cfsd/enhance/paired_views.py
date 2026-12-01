"""Evaluate four D session arms at identical cutoffs in independent B cameras."""

import argparse
from pathlib import Path
from shutil import copyfile

import numpy as np
from PIL import Image

from .d_export import digest
from .frames import asset, mask_image, read_json, write_json
from .heldout import quantiles, raster
from .paired_session import SLOTS
from .synthetic_reference import render


def snapshot(run, path, cutoff):
    candidates = [
        e for e in run["events"] if e["has_snapshot"] and int(e["cutoff_ns"]) <= cutoff
    ]
    event = candidates[-1]
    folder = path / "session/build" / event["snapshot"]["path"]
    source = read_json(folder / "source.json")
    if source["observation_cutoff_ns"] != event["cutoff_ns"] or not all(
        int(f["last_ns"]) <= cutoff and f["camera_id"] in run["cameras"]
        for f in source["source_frames"]
    ):
        raise ValueError(
            "geometry crossed evaluation cutoff or mapping-camera boundary"
        )
    return folder, source


def projection(folder, source, kind, ref):
    view = source["views"][kind]
    world = np.asarray(source["T_source_world_local"]) @ view["T_world_camera"]
    K = np.array([[1, 0, -0.5], [0, 1, -0.5], [0, 0, 1]]) @ view["K"]
    if not (
        np.allclose(world, ref["T_source_world_camera"], atol=1e-7, rtol=0)
        and np.allclose(K, ref["K"], atol=1e-7, rtol=0)
    ):
        raise ValueError("evaluation camera differs from D grid")
    p = asset(folder, view["depth"])
    z = np.load(p, allow_pickle=False)
    if not np.array_equal(z > 0, mask_image(asset(folder, view["support"])) > 0):
        raise ValueError("support and optical depth disagree")
    return z, digest(p)


def compare(work, recording, output):
    output.mkdir(parents=True, exist_ok=False)
    data = read_json(recording / "recording.json")
    origin = int(data["source_clock_origin_ns"])
    cutoffs = [origin + s * 100000000 + 7000000 for s in SLOTS]
    write_json(
        output / "times.json",
        dict(
            snapshots=[
                dict(snapshot_id=f"eval-{s}", observation_cutoff_ns=str(t))
                for s, t in zip(SLOTS, cutoffs)
            ]
        ),
    )
    truth = output / "eval-only"
    render(recording, output / "times.json", truth)
    catalog = read_json(truth / "index.json")
    tracking = {}
    rows = []
    costs = {}
    hashes = {}
    for voxel in ("0.12", "0.20"):
        arms = {c: work / f"{c}-{voxel}" for c in ("front", "dual")}
        runs = {c: read_json(p / "run.json") for c, p in arms.items()}
        ids = {
            c: [i for e in r["events"] for i in e["frames"]] for c, r in runs.items()
        }
        if ids["front"] != [i for i in ids["dual"] if i.startswith("front-")]:
            raise ValueError("front exposure history differs")
        for c, r in runs.items():
            if r["input_sha256"] != digest(recording / "SHA256SUMS") or r[
                "voxel_m"
            ] != float(voxel):
                raise ValueError("recording or density mismatch")
            events = r["events"]
            costs[f"{c}-{voxel}"] = dict(
                wall_s=r["wall_s"],
                frames=len(ids[c]),
                batches=len(events),
                fusion_ms=sum(e["fusion_ms"] for e in events),
                apply_p95_ms=float(np.percentile([e["wall_ms"] for e in events], 95)),
                peak_rss_kib=max(e["peak_rss_kib"] for e in events),
                final_points=events[-1]["static_points"],
                discarded=sum(e["discarded_samples"] for e in events),
            )
            hashes[f"{c}-{voxel}"] = digest(arms[c] / "session/build/index.json")
        history = {}
        for slot, cut in zip(SLOTS, cutoffs):
            selected = {c: snapshot(r, arms[c], cut) for c, r in runs.items()}
            for ref in (r for r in catalog["views"] if r["exposure_ns"] == str(cut)):
                k = ref["view"]
                observed = np.load(truth / ref["depth"], allow_pickle=False)
                obj = raster(truth / ref["objects"])
                moving = obj == catalog["moving_label"]
                valid = observed > 0
                past = history.setdefault(k, [])
                revealed = np.zeros_like(valid)
                if past:
                    old, old_z = past[-1]
                    revealed = old & ~moving & valid & (observed > old_z + 0.05)
                predictions = {}
                sources = {}
                for c, (folder, src) in selected.items():
                    predictions[c], h = projection(folder, src, k, ref)
                    sources[c] = dict(
                        snapshot=src["snapshot_id"],
                        depth_sha256=h,
                        age_ms=(cut - int(src["observation_cutoff_ns"])) / 1e6,
                    )
                common = (predictions["front"] > 0) & (predictions["dual"] > 0)
                row = dict(
                    slot=slot,
                    view=k,
                    cutoff_ns=str(cut),
                    voxel_m=float(voxel),
                    source=sources,
                    pixels=valid.size,
                    valid_reference=int(valid.sum()),
                    common=int(common.sum()),
                    common_reference=int((valid & common).sum()),
                    revealed=int(revealed.sum()),
                )
                for c, z in predictions.items():
                    keep = z > 0
                    err = np.abs(z - observed)
                    # A ghost candidate must match a previously visible moving surface
                    # at this fixed pixel while the current background is measurably farther.
                    ghost = np.zeros_like(valid)
                    for old, old_z in past:
                        ghost |= (
                            old
                            & ~moving
                            & valid
                            & keep
                            & (observed > old_z + 0.25)
                            & (np.abs(z - old_z) < 0.10)
                        )
                    row[c] = dict(
                        support=int(keep.sum()),
                        abstained=int((~keep).sum()),
                        intersection=int((keep & valid).sum()),
                        **quantiles(err[keep & valid]),
                        common_errors=quantiles(err[common & valid]),
                        revealed_support=int((revealed & keep).sum()),
                        ghost_candidates=int(ghost.sum()),
                    )
                    group = tracking.setdefault(
                        (voxel, c), dict(common=[], supported=[])
                    )
                    group["common"].append(err[common & valid])
                    group["supported"].append(err[keep & valid])
                    if k == "side" and slot in (125, 200):
                        stage = output / f"{voxel}-{slot}-{c}"
                        stage.mkdir()
                        folder, src = selected[c]
                        for name, dest in (
                            ("rgb", "geometry.png"),
                            ("support", "support.png"),
                        ):
                            copyfile(asset(folder, src["views"][k][name]), stage / dest)
                        for mask, name in (
                            (~keep, "unknown"),
                            (ghost, "ghost"),
                            (revealed, "revealed"),
                        ):
                            Image.fromarray(mask.astype("uint8") * 255).save(
                                stage / f"{name}.png"
                            )
                        copyfile(truth / ref["rgb"], stage / "reference.png")
                        for f in src["originals"]:
                            if f["available"]:
                                copyfile(
                                    asset(folder, f["path"]),
                                    stage / f"source-{f['camera_id']}.png",
                                )
                past.append((moving, observed))
                rows.append(row)
    summary = {}
    for (v, c), errors in tracking.items():
        subset = [r for r in rows if r["voxel_m"] == float(v)]
        sums = {
            k: sum(r[c][k] for r in subset)
            for k in (
                "support",
                "abstained",
                "intersection",
                "revealed_support",
                "ghost_candidates",
            )
        }
        for k in ("common", "common_reference", "revealed", "pixels"):
            sums[k] = sum(r[k] for r in subset)
        summary[f"{c}-{v}"] = dict(
            **sums,
            **{
                k + "_errors": quantiles(np.concatenate(seq))
                for k, seq in errors.items()
            },
        )
    write_json(
        output / "pairs.json",
        dict(
            source=catalog["source"],
            recording_sha256=digest(recording / "SHA256SUMS"),
            index_hashes=hashes,
            reference_index_sha256=digest(truth / "index.json"),
            summary=summary,
            costs=costs,
            rows=rows,
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("work", "recording", "output"):
        p.add_argument(name, type=Path)
    compare(**vars(p.parse_args()))
