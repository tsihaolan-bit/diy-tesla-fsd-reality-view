"""Run from the D checkout, with the pinned B cfsd.sensors on PYTHONPATH."""

import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np
from PIL import Image
from rv.sources import load_rig

from cfsd.geometry.cloud import transform
from cfsd.geometry.compare_visibility import compare
from cfsd.geometry.inputs import load, read, write
from cfsd.geometry.pipeline import build, publish, export


def relative_files(root):
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def target_scores(baseline, guarded):
    # B's scene generator is imported in the evaluator only, after both builds have finished.
    from cfsd.sensors import capture_sequence as oracle

    scores = []
    for row in read(baseline / "index.json")["snapshots"]:
        src = baseline / row["path"]
        meta = read(src / "source.json")
        cam = meta["views"]["side"]
        np.testing.assert_allclose(np.asarray(cam["K"])[:2, 2] - 0.5, oracle.K[:2, 2])
        source_pose = np.asarray(meta["T_source_world_local"]) @ np.asarray(
            cam["T_world_camera"]
        )
        t = (int(meta["observation_cutoff_ns"]) - oracle.EPOCH_NS) / 1e9
        objects = oracle._objects(42002)
        _, depth, labels = oracle._raster(source_pose, [*objects, oracle._moving(t)])
        _, clear, _ = oracle._raster(source_pose, objects)
        z = np.load(src / cam["depth"])
        target = depth.astype(float) / 1000
        record = compare(z, target)
        from cfsd.geometry.visibility import confidence

        actual = np.load(guarded / row["path"] / cam["depth"])
        np.testing.assert_array_equal(actual, np.where(confidence(z) == 0, z, 0))
        record.update(
            snapshot=row["snapshot_id"],
            occluded_pixels=int(((depth > 0) & (clear > depth)).sum()),
            moving_visible=int((labels == len(objects) + 2).sum()),
        )
        scores.append(record)
    return scores


def known(rig, capture, snapshot):
    answer = read(capture / "known_point.json")
    scene = load(rig / "observations.json")
    frame = next(f for f in scene["frames"] if f["frame_id"] == answer["frame_id"])
    u, v = answer["pixel_col_row"]
    z = np.load(rig / frame["depth_path"])[v, u]
    ray = np.linalg.solve(frame["K"], [u + 0.5, v + 0.5, 1]) * z
    local = transform(ray, frame["T_world_camera"])
    restore = np.array(snapshot["T_source_world_local"])
    point = transform(local, restore)
    # Independent reader selects left alone: load_rig re-zeroes the first left ego translation.
    cam = frame["camera_id"]
    raw = read(rig / "rig.json")
    cf = load_rig(rig, cams=[cam]).frames[cam][frame["rig_index"]]
    k = np.asarray(raw["cams"][cam]["K"])
    xyz = transform(np.linalg.solve(k, [u, v, 1]) * z, cf.T_world_ego @ cf.T_ego_cam)
    xyz += np.asarray(raw["frames"][cam][0][2])[:3, 3]
    other = transform(xyz, restore)
    np.testing.assert_allclose(
        [point, other],
        np.tile(answer["source_world_point_m"], (2, 1)),
        rtol=0,
        atol=1e-6,
    )
    return dict(
        frame_id=answer["frame_id"],
        uv=[u, v],
        expected=answer["source_world_point_m"],
        d_source_world_m=point.tolist(),
        load_rig_source_world_m=other.tolist(),
    )


def run(data, products, output):
    results = {}
    with TemporaryDirectory() as temp:
        temp = Path(temp)
        for variant in ("short", "full"):
            root = products / ("common-" + variant)
            rig = data / (variant + "-rig")
            pack = root / "build"
            index = read(pack / "index.json")
            interval = 15 if variant == "short" else 100
            kw = dict(
                front_camera="front", require_sync=True, key_every=interval, voxel=0.12
            )
            base = temp / (variant + "-base")
            tick = perf_counter()
            publish(build, base, rig / "observations.json", **kw)
            record = dict(
                baseline_wall_s=perf_counter() - tick, scores=target_scores(base, pack)
            )
            rig_snap = read(pack / index["snapshots"][0]["path"] / "source.json")
            record["known_point"] = known(rig, data / variant, rig_snap)
            record["input_hash"] = hashlib.sha256(
                (data / variant / "SHA256SUMS").read_bytes()
            ).hexdigest()
            record["sync"] = read(pack / "trajectory.json")["sync"]
            if variant == "short":
                with TemporaryDirectory() as alt:
                    other = Path(alt) / "rig"
                    shutil.copytree(rig, other)
                    cutoff = int(index["snapshots"][0]["observation_cutoff_ns"])
                    count = 0
                    for f in load(other / "observations.json")["frames"]:
                        if int(f["timestamp_ns"]) <= cutoff:
                            continue
                        p = other / f["rgb_path"]
                        with Image.open(p) as image:
                            size = image.size
                        Image.new("RGB", size, (7, 9, 11)).save(p)
                        p = other / f["depth_path"]
                        np.save(p, np.load(p) * 0.75)
                        count += 1
                    changed = temp / "changed"
                    publish(
                        build,
                        changed,
                        other / "observations.json",
                        **kw,
                        conservative=True,
                    )
                    name = index["snapshots"][0]["path"]
                    hashes = relative_files(pack / name)
                    assert hashes == relative_files(changed / name)
                    assert (
                        changed / index["snapshots"][-1]["path"] / "static.ply"
                    ).read_bytes() != (
                        pack / index["snapshots"][-1]["path"] / "static.ply"
                    ).read_bytes()
                    record["future_mutation"] = dict(
                        replaced_rgb_and_depth_frames=count,
                        unchanged_files=len(hashes),
                        first_snapshot_files_sha256=hashlib.sha256(
                            str(sorted(hashes.items())).encode()
                        ).hexdigest(),
                    )
                # Coarser input to the renderer via wider voxel fusion, same observations and target.
                for guard in (False, True):
                    tick = perf_counter()
                    publish(
                        build,
                        temp / f"coarse-{guard}",
                        rig / "observations.json",
                        conservative=guard,
                        **dict(kw, voxel=0.24),
                    )
                    record[f"voxel_024_guard_{guard}_wall_s"] = perf_counter() - tick
                record["voxel_024"] = target_scores(
                    temp / "coarse-False", temp / "coarse-True"
                )
            results[variant] = record
        rig = data / "skew33-rig"
        strict = subprocess.run(
            [
                sys.executable,
                "-m",
                "cfsd.geometry",
                "build",
                str(rig / "observations.json"),
                str(temp / "strict"),
                "--require-sync",
            ],
            text=True,
            capture_output=True,
        )
        assert (
            strict.returncode != 0
            and "no synchronized multicamera group" in strict.stderr
        )
        diagnostic = temp / "skew"
        publish(
            build,
            diagnostic,
            rig / "observations.json",
            front_camera="front",
            sync_rig=True,
            key_every=15,
            voxel=0.12,
        )
        trajectory = read(diagnostic / "trajectory.json")
        replay = temp / "skew-web"
        publish(export, replay, diagnostic)
        rows = read(replay / "index.json")["snapshots"]
        result = subprocess.check_output(
            [
                sys.executable,
                "-m",
                "cfsd.geometry",
                "replay",
                str(replay),
                "--at-ns",
                rows[-1]["observation_cutoff_ns"],
            ],
            text=True,
        )
        results["skew33"] = dict(
            strict_exit=strict.returncode,
            stderr=strict.stderr,
            sync=trajectory["sync"],
            replay_groups=len(trajectory["groups"]),
            snapshots=len(rows),
            last_replay=result,
            input_hash=hashlib.sha256(
                (data / "skew33/SHA256SUMS").read_bytes()
            ).hexdigest(),
        )
    write(output, results)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("data", "products", "output"):
        p.add_argument(k, type=Path)
    a = p.parse_args()
    run(a.data, a.products, a.output)
