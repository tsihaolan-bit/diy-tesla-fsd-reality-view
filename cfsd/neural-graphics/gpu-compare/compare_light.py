"""Run the fixed C adapter on Windows. Record the matrices actually used by the Light renderer."""
import hashlib
import json
import os
from pathlib import Path
import sys
import time
from timing import Timings

WORK = Path(os.environ["COMPARE_WORK"])
OUT = Path(os.environ["COMPARE_OUT"])
START = float(os.environ["COMPARE_START"])
INPUT = WORK.parent / "f-private/kitti-v77/rig"
UP = WORK / "up"
C = WORK / "C/cfsd/enhance/open_reality_view/kitti0009.py"
CAMERAS = []
EVENTS = {}
MAP_TICKS = []
TIMING = Timings(START, OUT/"events.json")


def event(name):
    TIMING.event(name, EVENTS)


def replace(text, match, new):
    if text.count(match) != 1:
        raise ValueError(f"Unexpected source around {match}")
    return text.replace(match, new)


def map_event(fs, snap):
    import torch
    if snap is None:
        raise RuntimeError(f"No geometry for {fs.tick_idx}")
    MAP_TICKS.append(fs.tick_idx)
    if fs.tick_idx == 50:
        torch.cuda.synchronize()
        if MAP_TICKS != list(range(51)):
            raise RuntimeError(MAP_TICKS)
        event("map_complete_s")


def pose(fs, matrix, intrinsics, dev, source):
    from rv import cuda_kernels
    if dev.type != "cuda":
        raise RuntimeError(str(dev))
    if not CAMERAS:
        import torch
        EVENTS.update(device=torch.cuda.get_device_name(), renderer="CUDA extension" if cuda_kernels.available(dev)
                      else "raster_torch on CUDA", depth_device=str(next(source.fusion.net.parameters()).device))
    CAMERAS.append(dict(index=fs.tick_idx, ts_ns=int(fs.tick_ts_ns), T_wc=matrix.tolist(), K=intrinsics.tolist()))
    if fs.tick_idx % 10 == 0:
        print(f"Light geometry/render tick {fs.tick_idx}/50", flush=True)


def run_live(path, run_name):
    from rv.runtime import thermal
    TIMING.monitor_light(thermal)
    text = Path(path).read_text(encoding="utf8")
    text = replace(text, 'faulthandler.register(signal.SIGUSR1, all_threads=True)',
                   'hasattr(signal,"SIGUSR1") and faulthandler.register(signal.SIGUSR1, all_threads=True)')
    text = replace(text, '        return snap, gc, t_ref, tex,',
                   '        map_event(fs, snap)\n        return snap, gc, t_ref, tex,')
    text = replace(text, '            T_cw = torch.tensor(se3_inv(T_we @ T_ego_cam)',
                   '            pose(fs, T_we @ T_ego_cam, K_t.cpu().numpy(), dev, source)\n'
                   '            T_cw = torch.tensor(se3_inv(T_we @ T_ego_cam)')
    text = replace(text, 'time.sleep((time.perf_counter() - wall) * (1.0 / duty - 1.0))',
                   'timing.sleep((time.perf_counter() - wall) * (1.0 / duty - 1.0), "thermal duty")')
    exec(compile(text, str(path), "exec"), dict(__file__=str(path), __name__=run_name,
                                               map_event=map_event, pose=pose, timing=TIMING))


def main():
    from pathlib import Path
    import numpy as np
    text = C.read_text(encoding="utf8")
    text = replace(text, "19555731159bc1bfe646b410f1bb9a021361cf759c8fd9bdcce5a6c0b5a0b7a0",
                   "edc38b6344077ef18a380a1291c022a8baa9a667b8bd5b7e7ac06b35aa1866ae")
    text = replace(text, 'subprocess.run(["sha256sum", "--quiet", "-c", "SHA256SUMS"], cwd=root, check=True)',
                   'verify(root)')
    text = replace(text, 'cv2.imread(str(root / rows[i]["cameras"][COLOR[cam]]["image"]))',
                   'cv2.imdecode(np.fromfile(root / rows[i]["cameras"][COLOR[cam]]["image"],dtype=np.uint8),cv2.IMREAD_COLOR)')
    text = replace(text, 'frame = av.VideoFrame.from_ndarray(main_bgr, format="bgr24")',
                   'if not recorded:\n                assert main_bgr.std() > 2\n                event("first_scene_s")\n'
                   '            frame = av.VideoFrame.from_ndarray(main_bgr, format="bgr24")')
    text = replace(text, 'runpy.run_path(str(upstream', 'run_live(str(upstream')
    text = replace(text, 'part.replace(args.mp4)', 'part.replace(args.mp4)\n    event("video_written_s")')
    sys.argv = [str(C), str(UP), str(INPUT), str(OUT / "Light.mp4")]
    def verify(root):
        for line in (root / "SHA256SUMS").read_text().splitlines():
            expected, name = line.split("  ",1)
            with (root / name).open("rb") as handle:
                if hashlib.file_digest(handle,"sha256").hexdigest() != expected:
                    raise ValueError(name)
    exec(compile(text, str(C), "exec"), dict(__file__=str(C), __name__="__main__", event=event, verify=verify, run_live=run_live))
    assert len(CAMERAS) == 51
    (OUT / "camera.json").write_text(json.dumps(CAMERAS), encoding="utf8")


if __name__ == "__main__":
    main()
