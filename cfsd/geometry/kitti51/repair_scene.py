"""Export checked, independent static and current layers using F's existing archive."""

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from filelock import FileLock

from repair_geometry import Observations, Splat, clean, sky_exclusions
from repair_objects import CurrentObjects
from train_export import F_SPZ, F_TIMELINE, digest, read, write


def repair_current(old, bundle, base, dest, tl, obs, tmp, stage, audit):
    worker = None
    if not tl.get("tracks"):
        # The original tracker writes scratch residuals. Never edit F's fused bundle.
        trackdir = Path(tmp) / "candidates"
        trackdir.mkdir()
        with (stage / "tracker.log").open("wb") as log:
            proc = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(old / "diy/tools/track_objects.py"),
                    str(bundle),
                    "--out",
                    str(trackdir),
                ],
                stdout=log,
                stderr=subprocess.STDOUT,
                check=False,
            )
        if proc.returncode == 0:
            worker = CurrentObjects(read(trackdir / "tracks.json"))
        audit["tracker"] = {
            "exit": proc.returncode,
            "log": "tracker.log",
            "fallback": "current observation",
        }
    sys.path.insert(0, str(old / "diy/tools"))
    from export_web3d import encode_spz

    peak = 0
    motion = {
        "coordinateFrame": "world_FLU",
        "times": [f["t"] for f in tl["frames"]],
        "types": worker.track["types"] if worker else {},
        "tracks": [],
        "frames": [[] for _ in tl["frames"]],
    }
    accepted_ids = set()
    for i, frame in enumerate(tl["frames"]):
        name = frame.get("objects")
        if not name:
            continue
        # The export may repeat the nearest object's name; use its true exposure.
        match = re.fullmatch(r"objects/f(\d+)\.spz", name)
        if not match:
            raise ValueError(f"Unexpected object path {name}")
        j = int(match[1])
        if i != j:
            # A nearest-exposure layer would keep a vehicle visible at its old pose.
            frame["objects"] = None
            continue
        item = Splat(base / name)
        keep, radii, report = clean(item, obs.evidence(item.xyz, [j]), False)
        point_count = int(keep.sum())
        poses = []
        if worker and point_count:
            xyz, color, radius, poses = worker.apply_with_poses(
                j,
                tl["frames"][j]["t"],
                item.xyz[keep],
                item.rgb[keep],
                radii[keep].max(1),
            )
            if poses:
                (dest / name).write_bytes(
                    encode_spz(
                        xyz,
                        np.rint(255 * color).astype(np.uint8),
                        tl["obj_sigma"],
                        scales=np.repeat(radius[:, None], 3, axis=1),
                        quats=np.tile([1.0, 0, 0, 0], (len(xyz), 1)),
                        alphas=np.full(
                            len(xyz), float(np.median(item.fields[1])) / 255
                        ),
                    )
                )
                point_count = len(xyz)
        if not poses:
            item.write(dest / name, keep, radii)
        motion["frames"][j] = poses
        accepted_ids.update(row[0] for row in poses)
        peak = max(peak, point_count)
        audit["frames"].append(
            dict(
                report,
                file=name,
                exposure=j,
                sha256=digest(dest / name),
                tracked_instances=len(poses),
                output=point_count,
            )
        )
    if not tl.get("tracks"):
        if worker:
            motion["tracks"] = [
                spec for spec in worker.track["tracks"] if spec["id"] in accepted_ids
            ]
        # Native motion metadata only. The upstream Web Viewer uses tl.tracks to
        # draw separate vehicle templates, which would duplicate our object SPZ.
        name = "motion-tracks.json"
        write(dest / name, motion)
        tl["motionTracks"] = name
        audit["motion_tracks_sha256"] = digest(dest / name)
    tl["obj_cap"] = peak


def repair(root, sky_map=None):
    root = Path(root).resolve()
    archive, old = root / "kitti-v77", root / "kitti-v75"
    published = archive / "site/color"
    if (
        digest(published / "static.spz") != F_SPZ
        or digest(published / "timeline.json") != F_TIMELINE
    ):
        raise ValueError("Expected F's published 51-group archive")
    base = published
    steps = 0
    trained = root / "kitti-v79/site"
    if (trained / "result.json").is_file():
        stats = read(trained / "result.json")
        if (
            stats["input_spz_sha256"] != F_SPZ
            or digest(trained / "trained/static.spz") != stats["static_sha256"]
            or digest(trained / "trained/timeline.json") != stats["timeline_sha256"]
        ):
            raise ValueError("Unexpected trained scene")
        base = trained / "trained"
        steps = stats["steps"]
    obs = Observations(archive)
    source = digest(base / "static.spz")
    # Put each revision beside the previous outputs. Only publish a complete scene.
    code = Path(__file__).parent
    inputs = [
        base / "timeline.json",
        archive / "rig/capture.json",
        *(
            code / n
            for n in (
                "repair_scene.py",
                "repair_geometry.py",
                "repair_objects.py",
                "layer_capture.py",
                "open_reality/stream_map.py",
                "reference-native-roi.png",
            )
        ),
    ]
    if sky_map:
        sky_map = Path(sky_map).resolve()
        inputs.append(sky_map)
    for cam in obs.cache:
        inputs.extend(
            archive / "cache/v3_kitti-0009-multisensor_S_768" / (cam + "." + k + ".npy")
            for k in ("depth", "mask")
        )
    inputs.extend(
        base / n
        for n in sorted(
            {
                f["objects"]
                for f in read(base / "timeline.json")["frames"]
                if f["objects"]
            }
        )
    )
    key = hashlib.sha256("".join(digest(p) for p in inputs).encode()).hexdigest()
    revision = key[:16]
    out = root / f"kitti-repair-{source[:10]}-{revision}"
    with FileLock(str(out) + ".lock", timeout=0):
        if (out / "site/result.json").is_file():
            result = read(out / "site/result.json")
            scene = out / "site/trained"
            if (
                digest(scene / "static.spz") != result["static_spz_sha256"]
                or digest(scene / "timeline.json") != result["timeline_sha256"]
                or ("motion_tracks_sha256" in result and
                    digest(scene / "motion-tracks.json") != result["motion_tracks_sha256"])
                or any(
                    digest(scene / f["file"]) != f["sha256"] for f in result["frames"]
                )
            ):
                raise ValueError(f"Previously exported scene changed: {scene}")
            return out
        with tempfile.TemporaryDirectory(dir=root, prefix="kitti-repair-") as tmp:
            stage = Path(tmp) / "deliver"
            site = stage / "site"
            dest = site / "trained"
            shutil.copytree(base, dest)
            tl = read(dest / "timeline.json")
            if len(tl["frames"]) != 51:
                raise ValueError("Expected 51 playback frames")
            audit = {
                "training_steps": steps,
                "source_spz_sha256": source,
                "input_fingerprint": key,
                "frames": [],
            }
            from layer_capture import capture

            exe = old / "sr-work/_bin/Release/vk_gaussian_splatting.exe"
            native = archive / "native"

            def record(mode, scene):
                if (
                    os.name == "nt"
                    and exe.is_file()
                    and (native / "trajectory.json").is_file()
                ):
                    try:
                        return capture(native, exe, scene, stage / "evidence", mode)
                    except (
                        OSError,
                        subprocess.SubprocessError,
                        ValueError,
                        StopIteration,
                    ) as e:
                        return {"error": str(e)}
                return {"status": "native capture unavailable"}

            audit["before"] = record("before", published)
            if base != published:
                audit["trained_before"] = record("trained-before", base)
            layer = Splat(base / tl["static"])
            votes = obs.evidence(layer.xyz, range(51))
            keep, radii, audit["static"] = clean(layer, votes, True)
            if sky_map:
                original = (
                    layer if base == published else Splat(published / "static.spz")
                )
                sky = sky_exclusions(original, Splat(sky_map), layer, votes)
                audit["sky"] = {
                    "spz_sha256": digest(sky_map),
                    "additional_removed": int((sky & keep).sum()),
                    "measured_removed": int(((votes[0] > 0) & sky & keep).sum()),
                }
                keep &= ~sky
                audit["static"]["kept"] = int(keep.sum())
                audit["static"]["measured_kept"] = int(((votes[0] > 0) & keep).sum())
                audit["static"]["measured_static_kept"] = int(
                    ((votes[5] > 0) & keep).sum()
                )
            if not keep.any():
                raise ValueError("All static geometry rejected; preserving input")
            layer.write(dest / tl["static"], keep, radii)
            tl["n_static"] = int(keep.sum())
            tl["bounds"] = [
                layer.xyz[keep].min(axis=0).tolist(),
                layer.xyz[keep].max(axis=0).tolist(),
            ]
            repair_current(old, archive / "bundle", base, dest, tl, obs, Path(tmp), stage, audit)
            write(dest / "timeline.json", tl)
            shutil.copyfile(old / "diy/viewer/viewer3d.html", site / "viewer3d.html")
            shutil.copytree(old / "diy/assets", site / "assets")
            audit["after"] = record("after", dest)
            before, after = audit["before"], audit["after"]
            if "reference_pale_remaining" in after and before.get("attribution") in (
                "static",
                "current",
            ):
                audit["native_roi"] = {
                    "dominant_layer": before["attribution"],
                    "reference_pale_before": before["reference_pale_remaining"],
                    "reference_pale_after": after["reference_pale_remaining"],
                    "both_image_hashes": [
                        before["both_image_sha256"],
                        after["both_image_sha256"],
                    ],
                }
            audit["static_spz_sha256"] = digest(dest / "static.spz")
            audit["timeline_sha256"] = digest(dest / "timeline.json")
            write(site / "result.json", audit)
            stage.rename(out)
        return out
