import os
import sys
import time
from pathlib import Path

root = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(root / "b"), str(root / "diy")]
from cfsd.sensors import kitti_clip, kitti_training

# Persist each capped source response. Keep B's calibration and split unchanged.
fetch = kitti_clip._fetch
def cached(name, cap):
    path = root / "raw" / name
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        for attempt in range(5):
            try:
                data = fetch(name, cap)
                path.write_bytes(data)
                break
            except OSError:
                if attempt == 4:
                    raise
                time.sleep(2 ** attempt)
    data = path.read_bytes()
    assert 0 < len(data) <= cap
    return data

kitti_clip._fetch = cached
# B publishes POSIX UTF-8 manifests. Preserve LF on Windows.
write_text = Path.write_text
def write_lf(self, data, encoding=None, errors=None, newline=None):
    return write_text(self, data, encoding=encoding, errors=errors, newline="\n" if newline is None else newline)
Path.write_text = write_lf
if not (root / "kitti").exists():
    result = kitti_clip.prepare(root / "kitti")
    print("observed", result["observed_index_sha256"], flush=True)
