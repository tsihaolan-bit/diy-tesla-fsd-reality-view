"""Train the previous factory film recipe on the exact observations of the welding replay."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import sys
import time
import zipfile

import numpy as np
from factory_map import K, OPT, NED, frame, fuse_frames, load_poses
from factory_train import train
from welding_fetch import CAMS, PASS


def prepare(private, work):
    sys.path.insert(0, str(private / "kitti-v75/diy"))
    from rv.memory import PointMemory
    from rv.sources import load_rig

    start = time.monotonic()
    raw = private / "welding/raw"
    previous = json.loads((private / "welding/run-film/measurements.json").read_bytes())
    indices = previous["ingested"]
    assert PASS not in indices and previous["holdout"] not in CAMS
    rig, bundle = work / "rig", work / "bundle"
    for path in (rig, bundle / "front", bundle / "objects"):
        path.mkdir(parents=True, exist_ok=True)
    poses = load_poses(raw)
    ego = poses[CAMS[0]] @ np.linalg.inv(OPT) @ NED
    with ExitStack() as stack:
        archives = {p.stem: stack.enter_context(zipfile.ZipFile(p)) for p in raw.glob("*.zip")}
        cams, frames = {}, {}
        for cam in CAMS:
            ext = np.linalg.inv(ego[0]) @ poses[cam][0]
            cams[cam] = dict(T_ego_cam=ext.tolist(), K=K.tolist(), size=[640, 640])
            frames[cam] = []
            (rig / cam).mkdir(exist_ok=True)
            for i in indices:
                name = f"{cam}/{i:06}.png"
                (rig / name).write_bytes(frame(archives, "image", cam, i))
                frames[cam].append([i / 10, name, (poses[cam][i] @ np.linalg.inv(ext)).tolist()])
        (rig / "rig.json").write_text(json.dumps(dict(name="CarWelding_P1000", cams=cams, frames=frames)))
        scene = load_rig(str(rig))
        track = scene.ego_track()
        optical = {c: [v.T_world_ego @ v.T_ego_cam for v in scene.frames[c]] for c in CAMS}
        origin = np.asarray(frames[CAMS[0]][0][2])[:3, 3]
        actual_target = poses[previous["holdout"]][PASS].copy()
        actual_target[:3, 3] -= origin
        assert np.allclose(actual_target, previous["cam_to_world"], atol=1e-5)
        memory = PointMemory(voxel=.045, radius=100, device="cuda")
        timeline = []
        for j, i, _, hits in fuse_frames(rig, optical, track, memory, archives,
                np.arange(indices[-1]+1)/10, indices, alignment=(None, [1,0,2], [1,-1,1]), cameras=CAMS):
            timeline.append(dict(t=(i-indices[0])/10, T_we=track[j].tolist(),
                                 ground=float(track[j][2,3]-.60), objects=None))
        np.savez(bundle/"static.npz", xyz=memory.xyz.cpu().numpy(), rgb=memory.rgb.cpu().numpy(),
                 w=memory.w.cpu().numpy(), sigma=np.float32(.037), voxel=np.float32(.045))
        (bundle/"timeline.json").write_text(json.dumps(dict(title="CarWelding P1000", fps=2, frames=timeline)))
        (work/"map.json").write_text(json.dumps(dict(indices=indices, cameras=CAMS, origin=origin.tolist(),
            lidar_hits=hits, initial_fused=len(memory), seconds=time.monotonic()-start), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private", type=Path)
    private = parser.parse_args().private.resolve()
    work = private / "welding/full"
    if (work / "train30000/resources.json").exists():
        raise SystemExit("Completed reference exists")
    if not (work / "map.json").exists():
        prepare(private, work)
    train(private, 30000, 550000, 800000, 1., work=work)
