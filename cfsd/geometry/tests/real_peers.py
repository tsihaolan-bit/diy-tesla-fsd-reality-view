"""Evaluate a sealed real recording using fixed, read-only E and C implementations."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from PIL import Image
from cfsd.geometry.cloud import project
from cfsd.geometry.inputs import K_edge, read, write
from cfsd.geometry.session import digest


def tree(path):
    hashes = {
        p.relative_to(path).as_posix(): digest(p)
        for p in sorted(path.rglob("*"))
        if p.is_file()
    }
    return hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()


def verify(robot, mapped, mutated, out):
    from cfsd.enhance.observed_view import evaluate
    from cfsd.viewer.live import LiveLibrary

    scene = mapped / "scene"
    snapshots = read(scene / "web/index.json")["snapshots"]
    count = len(read(robot / "rig/observations.json")["observations"])
    middle = snapshots[len(snapshots) // 2]
    cutoff = int(middle["observation_cutoff_ns"])
    live = LiveLibrary(
        mapped / "live",
        robot / "rig",
        final_cutoff=snapshots[-1]["observation_cutoff_ns"],
    )
    status = json.loads(live.response())
    assert (
        status["status"] == "live"
        and status["final_snapshot_id"] == snapshots[-1]["snapshot_id"]
    ), status.get("error")
    replay = status["scene"]["sensor_replay"]
    assert len(replay["originals"]) == count and len(
        status["scene"]["snapshots"]
    ) == len(snapshots)
    prefix = {}
    for r in snapshots:
        name = r["path"]
        if int(r["observation_cutoff_ns"]) <= cutoff:
            for part in ("web", "build"):
                rel = Path(part) / name
                before = tree(scene / rel)
                assert before == tree(mutated / "scene" / rel)
                prefix[str(rel)] = before
    rel = Path("web") / snapshots[-1]["path"] / "static.spz"
    orig, changed = digest(scene / rel), digest(mutated / "scene" / rel)
    assert orig != changed
    ref = read(robot / "evaluation/reference.json")
    traj = read(scene / "web/trajectory.json")["groups"]
    used = {o["frame_id"] for g in traj for o in g["observations"]}
    assert used.isdisjoint(f["frame_id"] for f in ref["frames"])
    output = []
    with TemporaryDirectory() as temp:
        for f in ref["frames"]:
            stamp = min(int(f["timestamp_ns"]), int(f["depth_timestamp_ns"]))
            r = next(
                r
                for r in reversed(snapshots)
                if int(r["observation_cutoff_ns"]) < stamp
            )
            folder = scene / "build" / r["path"]
            meta = read(folder / "source.json")
            cam = dict(
                K=K_edge(f["K"], ref["pixel_center"]),
                T_world_camera=np.linalg.inv(meta["T_source_world_local"])
                @ f["T_source_world_camera"],
                image_width=f["image_width"],
                image_height=f["image_height"],
            )
            with np.load(folder / "bundle/static.npz") as b:
                idx, v, u, z = project(b["xyz"], cam)
                rgb = np.zeros((cam["image_height"], cam["image_width"], 3), np.uint8)
                rgb[v, u] = b["rgb"][idx]
            dp = np.zeros(rgb.shape[:2], np.float32)
            dp[v, u] = z
            with Image.open(robot / "evaluation" / f["depth_path"]) as im:
                measured = np.array(im) * 0.001
            with Image.open(robot / "evaluation" / f["rgb_path"]) as im:
                photo = np.array(im.convert("RGB"))
            metric = evaluate(dp, rgb, measured, photo, Path(temp))
            both = (dp > 0) & (measured > 0)
            output.append(
                dict(
                    frame=f["frame_id"],
                    stamp_ns=f["timestamp_ns"],
                    cutoff_ns=r["observation_cutoff_ns"],
                    snapshot=r["path"],
                    reference_sha256=digest(robot / "evaluation" / f["depth_path"]),
                    counts=metric["counts"],
                    depth_abs_sum_m=float(abs(dp[both] - measured[both]).sum()),
                    rgb_mae=metric["groups"]["intersection"]["rgb_mae_8bit"],
                    depth_p95_m=metric["groups"]["intersection"]["p95_m"],
                )
            )
    totals = {k: sum(m["counts"][k] for m in output) for k in output[0]["counts"]}
    total = totals["support"] + totals["unknown"]
    write(
        out,
        dict(
            input=read(robot / "robot.json"),
            D=read(mapped / "record.json"),
            E=dict(
                status=status["status"],
                sequence=status["sequence"],
                snapshots=len(snapshots),
                originals=count,
                ticks=len(replay["ticks"]),
                final_id=status["final_snapshot_id"],
                discarded=status["discarded"],
            ),
            mutation=dict(
                changed_frames=read(mutated / "record.json")["modified_future"],
                prefix_trees=prefix,
                cutoff_ns=str(cutoff),
                original_last_spz=orig,
                modified_last_spz=changed,
            ),
            C=dict(
                frames=len(output),
                pixels=total,
                totals=totals,
                known_fraction=totals["support"] / total,
                depth_mae_m=sum(r["depth_abs_sum_m"] for r in output)
                / totals["intersection"],
                rgb_mae=sum(
                    (r["rgb_mae"] or 0) * r["counts"]["intersection"] for r in output
                )
                / totals["intersection"],
                per_target=output,
            ),
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("robot", "mapped", "mutated", "out"):
        p.add_argument(name, type=Path)
    verify(**vars(p.parse_args()))
