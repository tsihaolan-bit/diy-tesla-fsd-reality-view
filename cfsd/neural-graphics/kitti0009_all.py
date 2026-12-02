"""Run B's 51-group adapter on Windows, reusing the earlier verified private capture."""
import argparse
from pathlib import Path
import sys
import time


def prepare(old, work):
    sys.path.insert(0, str(work / "b"))
    from cfsd.sensors import kitti_multisensor as adapter

    fetch = adapter._fetch
    def cached(name, cap):
        path = old / "raw" / name
        if not path.exists() and name.endswith(".png"):
            parts = Path(name).parts
            camera = {"image_00": "mono_left", "image_01": "mono_right", "image_02": "kitti-0009", "image_03": "right"}[parts[1]]
            path = old / "four-rig/rgb" / f"{camera}-{int(Path(name).stem):04d}.png"
        if not path.exists():
            path = work / "download" / name
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            for attempt in range(4):
                try:
                    path.write_bytes(fetch(name, cap))
                    break
                except OSError:
                    if attempt == 3:
                        raise
                    time.sleep(2 ** attempt)
        data = path.read_bytes()
        if not 0 < len(data) <= cap:
            raise ValueError(name)
        return data

    adapter._fetch = cached
    print(adapter.prepare(work / "rig"), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old", type=Path)
    parser.add_argument("work", type=Path)
    options = parser.parse_args()
    prepare(options.old.resolve(), options.work.resolve())
