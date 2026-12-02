"""Export F's sky-fix geometry with locally verified appearance from its 1500-step checkpoint."""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import torch
from filelock import FileLock
from scipy.spatial import cKDTree

from repair_geometry import Observations, Splat, project
from repair_scene import repair_current
from train_export import digest, read, write

# Receipts from F/c35dbff. Verify the private checkpoint before deserializing it.
PIN = {
    "follow-all/frames.json": "f4483c1f6e5a1474639eabe349ae39b9262568a46f917ffe5af1408420ebc36c",
    "scene/static.spz": "2e96c0350c130c06ce3c4df4d1b7f9806803fa0e00fb48934f8cca1f913d02bb",
    "scene/timeline.json": "376ce60edb1be7c28aab02299ffaa6b465fd4135599afd3d717ea26ad1916134",
    "optimization/checkpoint.pt": "37094d21d3af6391fc5e13bcc5b3e1445606a680a2a510e30163905e932b1b57",
    "optimization/site/trained/static.spz": "0960a41601da9fd303cb08f496950ce1b7ba08caf74ff793b558d8a07c534ed5",
    "bundle/static.npz": "0bb7d6226c9e31f676c94275666a46451bb75a5876a1791b2bf07a7b9bc4c573",
}
SH_C0 = 0.28209479177387814


def donors(fix):
    from rv.carve import ego_corridor_keep, traffic_swept_keep

    ck = torch.load(
        fix / "optimization/checkpoint.pt", map_location="cpu", weights_only=False
    )
    if ck["step"] != 1500:
        raise ValueError("Expected final 1500-step checkpoint")
    p = ck["params"]
    means = p["means"].numpy()
    opacity = torch.sigmoid(p["opacities"]).numpy().reshape(-1)
    scale = p["scales"].exp().numpy().max(axis=1)
    idx = np.flatnonzero(opacity > 0.02)
    report = {"checkpoint_centres": len(means), "opacity_above_002": len(idx)}
    idx = idx[scale[idx] <= 0.6]
    report["after_scale_limit"] = len(idx)
    frames = read(fix / "bundle/timeline.json")["frames"]
    drive = np.asarray([f["T_we"] for f in frames])[::4, :2, 3]
    idx = idx[cKDTree(drive).query(means[idx, :2])[0] < 36]
    report["after_distance_crop"] = len(idx)
    idx = idx[ego_corridor_keep(means[idx], frames)]
    report["after_ego_corridor"] = len(idx)
    if (fix / "optimization/trained/tracks.json").is_file():
        idx = idx[
            traffic_swept_keep(
                means[idx], read(fix / "optimization/trained/tracks.json")
            )
        ]
    report["after_traffic_crop"] = len(idx)
    actual = Splat(fix / "optimization/site/trained/static.spz")
    report["trained_spz"] = len(actual.xyz)
    # Use the published export as the definitive survivor list. The audit above
    # repeats floating-point culls on CPU, which can round threshold ties differently.
    eligible = np.flatnonzero(opacity > 0.02)
    if not len(eligible):
        raise ValueError("No visible centres in the pinned trained checkpoint")
    dist, match = cKDTree(means[eligible]).query(actual.xyz)
    exact = dist <= np.sqrt(3) * 0.501 / (1 << actual.header[4])
    indices = eligible[match[exact]]
    report["export_centres_matched_to_checkpoint"] = int(exact.sum())
    report["cpu_cull_count_minus_published"] = len(idx) - len(actual.xyz)
    good = (opacity[indices] >= 0.35) & (scale[indices] <= 0.16)
    indices = indices[good]
    report["compact_opaque_donors"] = len(indices)
    with np.load(fix / "bundle/static.npz") as seed:
        report["fusion_seed"] = len(seed["xyz"])
    report["initial_highest_weight"] = min(report["fusion_seed"], 120000)
    report["mcmc_cap"] = 120000
    color = np.clip(p["sh0"].numpy()[indices, 0] * SH_C0 + 0.5, 0, 1)
    return means[indices], color, report


def recolor(layer, xyz, dc, obs, cache):
    fields = layer.fields[2].copy()
    counts = {
        "fusion_centres": len(layer.xyz),
        "near_checkpoint": 0,
        "supported_two_exposures": 0,
        "color_changed": 0,
    }
    if not len(xyz):
        return fields, counts
    d, index = cKDTree(xyz).query(layer.xyz, distance_upper_bound=0.085, workers=2)
    ids = np.flatnonzero(np.isfinite(d))
    counts["near_checkpoint"] = len(ids)
    old = layer.rgb[ids]
    # Bound the change to 12 RGB8 levels and 10% of original luminance.
    proposed = old + np.clip((dc[index[ids]] - old) * 0.5, -12 / 255, 12 / 255)
    luma = np.array([0.2126, 0.7152, 0.0722])
    bright = old @ luma
    fraction = np.minimum(1, 0.10 * bright / np.maximum(bright - proposed @ luma, 1e-8))
    proposed = old + (proposed - old) * fraction[:, None]
    packed = (
        np.rint(((proposed - 0.5) * (0.15 / SH_C0) + 0.5) * 255)
        .clip(0, 255)
        .astype(np.uint8)
    )
    proposed = np.clip((packed / 255 - 0.5) * (SH_C0 / 0.15) + 0.5, 0, 1)
    wins = np.zeros(len(ids), np.int32)
    views = wins.copy()
    dynamic = np.zeros(len(ids), bool)
    rgb = {c: np.load(cache / (c + ".rgb.npy"), mmap_mode="r") for c in obs.cache}
    surface = layer.xyz[ids]
    for i, row in enumerate(obs.rows):
        seen = np.zeros(len(ids), bool)
        improve = seen.copy()
        worse = seen.copy()
        for c, (depth, masks) in obs.cache.items():
            zbuf = depth[i]
            K = np.asarray(obs.meta["calibration"][c]["K"], np.float32)
            pose = np.array(row["cameras"][c]["T_world_camera"], np.float64)
            pose[:3, 3] -= obs.origin
            ix, v, u, z = project(surface, pose, K, zbuf.shape)
            supported = np.abs(zbuf[v, u] - z) < (0.10 + 0.008 * z)
            mask = masks[i, v, u].astype(bool)
            dynamic[ix[supported & mask]] = True
            hit = supported & ~mask
            ix, v, u = ix[hit], v[hit], u[hit]
            color = rgb[c][i, v, u].astype(float) / 255
            gain = np.abs(old[ix] - color).mean(1) - np.abs(proposed[ix] - color).mean(
                1
            )
            seen[ix] = True
            improve[ix[gain > 1 / 255]] = True
            worse[ix[gain < -1 / 255]] = True
        views += seen
        wins += improve & ~worse
    supported = (views >= 2) & ~dynamic
    chosen = supported & (wins >= 2) & (3 * wins >= 2 * views)
    fields[ids[chosen]] = packed[chosen]
    counts.update(
        supported_two_exposures=int(supported.sum()),
        color_changed=int(np.any(fields != layer.fields[2], axis=1).sum()),
    )
    return fields, counts


def fixed_pose(fix, stage, timeline):
    rows = read(fix / "follow-all/frames.json")
    if len(rows) != 151 or any(
        abs(r["time"] - i / 30) > 1e-6 for i, r in enumerate(rows)
    ):
        raise ValueError("Expected F's 151 follow-rear poses at 30 Hz")
    pose = rows[75]
    project = read(fix / "native/handoff-tesla.vkgs")
    project["camera"] = pose["camera"]
    project["cameras"] = [pose["camera"]]
    project["renderer"].update(pipeline=3, dlssEnabled=True, dlssSizeMode=1)
    layers = {"static": timeline["static"]}
    name = timeline["frames"][pose["exposure"]].get("objects")
    if name and len(Splat(stage / "scene" / name).xyz):
        layers["current"] = name
    transforms = {x["name"]: x for x in project["splats"]}
    project["splatSets"] = [
        {"id": i, "path": "scene/" + name} for i, name in enumerate(layers.values())
    ]
    project["splats"] = [
        dict(transforms[k], name=k, splatSetId=i, show=True)
        for i, k in enumerate(layers)
    ]
    write(stage / "follow-2p5.vkgs", project)


def export(private):
    work = private / "kitti-v77"
    old = private / "kitti-v75"
    upstream = old / "diy"
    fix = work / "sky-fix"
    base = fix / "scene"
    cache = fix / "cache/v3_kitti-0009-multisensor_S_768"
    for name, sha in PIN.items():
        if digest(fix / name) != sha:
            raise ValueError(f"c35dbff input differs: {name}")
    obs = Observations(work, fix / "cache")
    tl = read(base / "timeline.json")
    if len(tl["frames"]) != 51:
        raise ValueError("Expected 51 exposures")
    code = Path(__file__).parent
    dependencies = [
        code / n
        for n in (
            "coverage_export.py",
            "repair_geometry.py",
            "repair_scene.py",
            "repair_objects.py",
            "open_reality/stream_map.py",
        )
    ]
    dependencies.extend(
        [
            work / "rig/capture.json",
            fix / "bundle/timeline.json",
            fix / "native/handoff-tesla.vkgs",
            upstream / "tools/track_objects.py",
        ]
    )
    dependencies.extend(
        cache / (cam + "." + kind + ".npy")
        for cam in obs.cache
        for kind in ("depth", "mask", "rgb")
    )
    for frame in read(fix / "bundle/timeline.json")["frames"]:
        if frame.get("objects"):
            dependencies.append(fix / "bundle" / frame["objects"])
    if (fix / "optimization/trained/tracks.json").exists():
        dependencies.append(fix / "optimization/trained/tracks.json")
    if (fix / "bundle/tracks.json").exists():
        dependencies.append(fix / "bundle/tracks.json")
    for frame in tl["frames"]:
        dependencies.extend(
            base / frame[k] for k in ("front", "objects") if frame.get(k)
        )
    key = hashlib.sha256(
        "".join(
            [*PIN.values(), *(digest(p) for p in dict.fromkeys(dependencies))]
        ).encode()
    ).hexdigest()
    out = private / ("kitti-coverage-" + key[:16])
    with FileLock(str(out) + ".lock"):
        if out.exists():
            receipt = read(out / "result.json")
            if receipt["input_key"] != key or any(
                digest(out / n) != h for n, h in receipt["outputs"].items()
            ):
                raise ValueError(f"Previously published export changed: {out}")
            return out
        with tempfile.TemporaryDirectory(dir=private) as tmp:
            stage = Path(tmp) / "delivery"
            scene = stage / "scene"
            shutil.copytree(base, scene)
            sys.path.insert(0, str(upstream))
            xyz, color, stats = donors(fix)
            layer = Splat(base / tl["static"])
            packed, counts = recolor(layer, xyz, color, obs, cache)
            geometry_hash = hashlib.sha256()
            for k in (0, 1, 3, 4):
                geometry_hash.update(layer.fields[k])
            layer.fields[2] = packed
            layer.write(scene / tl["static"], np.ones(len(layer.xyz), bool))
            saved = Splat(scene / tl["static"])
            if saved.header != layer.header or not all(
                np.array_equal(a, b) for a, b in zip(saved.fields, layer.fields)
            ):
                raise ValueError(
                    "SPZ roundtrip changed geometry, opacity, ordering or encoded appearance"
                )
            result = {
                "input_key": key,
                "inputs": PIN,
                "steps_reused": 1500,
                "new_training_steps": 0,
                "density": stats,
                "appearance": counts,
                "unchanged_position_alpha_scale_rotation_sha256": geometry_hash.hexdigest(),
                "frames": [],
            }
            repair_current(
                old, fix / "bundle", base, scene, tl, obs, Path(tmp), stage, result
            )
            write(scene / "timeline.json", tl)
            fixed_pose(fix, stage, tl)
            shutil.copyfile(upstream / "viewer/viewer3d.html", stage / "viewer3d.html")
            assets = old / "site/assets"
            shutil.copytree(
                assets if assets.is_dir() else upstream / "assets", stage / "assets"
            )
            result["outputs"] = {
                p.relative_to(stage).as_posix(): digest(p)
                for p in scene.rglob("*")
                if p.is_file()
            }
            result["outputs"]["follow-2p5.vkgs"] = digest(stage / "follow-2p5.vkgs")
            write(stage / "result.json", result)
            stage.rename(out)
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private", type=Path)
    parser.add_argument(
        "--open",
        action="store_true",
        help="Open F's exact 2.500 s follow pose using the existing native executable",
    )
    parser.add_argument(
        "--film",
        action="store_true",
        help="Record the 151 matching follow-rear frames using F's existing renderer",
    )
    parser.add_argument(
        "--f-scripts", type=Path, help="Directory containing F c35dbff kitti0009_srq.py"
    )
    args = parser.parse_args()
    private = args.private.resolve()
    output = export(private)
    print(output / "scene", flush=True)
    if args.film:
        from coverage_film import render

        scripts = args.f_scripts or private.parent / "agent-f/cfsd/neural-graphics"
        print(render(private, output, scripts.resolve()), flush=True)
    if args.open:
        exe = private / "kitti-v75/sr-work/_bin/Release/vk_gaussian_splatting.exe"
        subprocess.run(
            [str(exe), "--inputProject", "follow-2p5.vkgs", "--size", "1280", "720"],
            cwd=output,
            check=True,
        )
