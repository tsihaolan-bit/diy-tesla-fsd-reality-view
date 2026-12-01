"""Post-build checks for the pinned B procedural recording. E and B are read-only imports."""

import argparse
import hashlib
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image
from cfsd.geometry.inputs import read, write
from cfsd.geometry.stream import stream
from .round2_common import relative_files, target_scores


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cutoff_check(src, full, five):
    with TemporaryDirectory() as work:
        temp = Path(work)
        rig = temp / "rig"
        shutil.copytree(src, rig)
        path = rig / "observations.json"
        doc = read(path)
        cal = read(rig / doc["rig_path"])
        cutoff = int(
            read(five / "web/index.json")["snapshots"][-1]["observation_cutoff_ns"]
        )
        changed = 0
        for row in doc["observations"]:
            cid = row["camera_id"]
            if cid != doc["primary_camera_id"] or int(row["timestamp_ns"]) <= cutoff:
                continue
            photo = rig / cal["frames"][cid][row["rig_index"]][1]
            with Image.open(photo) as im:
                size = im.size
            Image.new("RGB", size, (11, 22, 33)).save(photo)
            dep = rig / row["depth_path"]
            np.save(dep, np.load(dep) * 0.75)
            changed += 1
        # The changed copy is a diagnostic mutation and has no B recording manifest.
        doc["input_sha256"] = None
        write(path, doc)
        out = temp / "changed"
        stream(path, out)
        same = {}
        for row in read(five / "web/index.json")["snapshots"]:
            name = row["path"]
            for kind in ("web", "build"):
                sub = Path(kind) / name
                hashes = relative_files(full / sub)
                assert hashes == relative_files(five / sub) == relative_files(out / sub)
                same[str(sub)] = dict(
                    file_count=len(hashes),
                    tree_sha256=hashlib.sha256(
                        "".join(
                            f"{v}  {k}\n" for k, v in sorted(hashes.items())
                        ).encode()
                    ).hexdigest(),
                )
        last = (
            Path("web")
            / read(full / "web/index.json")["snapshots"][-1]["path"]
            / "static.spz"
        )
        before, after = digest(full / last), digest(out / last)
        assert changed and before != after
        return dict(
            replaced_front_rgb_and_depth=changed,
            cutoff_ns=str(cutoff),
            unchanged=same,
            last_spz_original=before,
            last_spz_mutated=after,
        )


def run(rig, full, five, raw):
    from cfsd.viewer.catalog import Library

    scene = Library(d_export=full, b_capture=rig).scenes[0]
    replay = scene["sensor_replay"]
    assert len(scene["snapshots"]) == len(read(full / "web/index.json")["snapshots"])
    assert replay["input_sha256"] == read(full / "recording.json")["input_sha256"]
    traj = read(full / "web/trajectory.json")["groups"]
    for row in traj:
        for img in row["originals"]:
            assert digest(full / "web" / img["path"]) == img["sha256"]
    return dict(
        input_observations_sha256=digest(rig / "observations.json"),
        recording_sha256=replay["input_sha256"],
        web_index_sha256=digest(full / "web/index.json"),
        e_readback=dict(
            ticks=len(replay["ticks"]),
            photos=len(replay["originals"]),
            geometry_snapshots=len(scene["snapshots"]),
            d_verified_originals=len(traj),
        ),
        future_mutation=cutoff_check(rig, full, five),
        side_pairs=target_scores(raw / "build", full / "build"),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("rig", "full", "five", "raw", "output"):
        parser.add_argument(key, type=Path)
    a = parser.parse_args()
    write(a.output, run(a.rig, a.full, a.five, a.raw))
