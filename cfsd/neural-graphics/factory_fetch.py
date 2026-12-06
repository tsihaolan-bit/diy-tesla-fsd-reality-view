"""Download the pinned CMU factory drive, resuming partial archives."""
import concurrent.futures
import hashlib
import json
from pathlib import Path
import sys
import time

import requests

REV = "388faf9c800568cfc6828fa47e063f8369397eb3"
DATA = "https://huggingface.co/datasets/theairlabcmu/TartanGround"
FOLDER = "AbandonedFactory2/Data_diff/P1000"


def download(root, row):
    name = Path(row["path"]).name
    target = root / name
    temp = target.with_suffix(".partial")
    start = time.monotonic()
    for attempt in range(6):
        try:
            if not target.exists() and (not temp.exists() or temp.stat().st_size != row["size"]):
                offset = temp.stat().st_size if temp.exists() else 0
                headers = {"Range": f"bytes={offset}-"} if offset else {}
                url = f'{DATA}/resolve/{REV}/{row["path"]}?download=true'
                with requests.get(url, headers=headers, stream=True, timeout=(20,75)) as r:
                    r.raise_for_status()
                    append = offset and r.status_code == 206
                    if append and not r.headers.get("Content-Range","").startswith(f"bytes {offset}-"):
                        raise ValueError("Range mismatch")
                    with temp.open("ab" if append else "wb") as f:
                        for block in r.iter_content(1024*1024):
                            f.write(block)
            path = target if target.exists() else temp
            with path.open("rb") as f:
                digest = hashlib.file_digest(f,"sha256").hexdigest()
            if digest != row["lfs"]["oid"] or path.stat().st_size != row["size"]:
                if path == temp and path.stat().st_size >= row["size"]:
                    temp.unlink()
                raise ValueError("Archive hash or length mismatch")
            if path == temp:
                temp.rename(target)
            elapsed = round(time.monotonic()-start,2)
            print(name, row["size"], elapsed, flush=True)
            return dict(file=name, bytes=row["size"], sha256=digest, seconds=elapsed)
        except (OSError, ValueError) as error:
            print(name, type(error).__name__, str(error).split("?")[0][:110], flush=True)
            if attempt == 5:
                raise
            time.sleep(2**attempt)


if __name__ == "__main__":
    root = Path(sys.argv[1])
    root.mkdir(exist_ok=True, parents=True)
    start = time.monotonic()
    resp = requests.get(f"https://huggingface.co/api/datasets/theairlabcmu/TartanGround/tree/{REV}/{FOLDER}", timeout=30)
    resp.raise_for_status()
    rows = [r for r in resp.json() if Path(r["path"]).name.startswith(("image_","depth_","lidar.","imu.","metadata."))]
    if len(rows) != 27:
        raise ValueError("Expected 27 archives")
    rows.sort(key=lambda r:(Path(r["path"]).name not in ("metadata.zip","imu.zip"),r["size"]))
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        files = list(pool.map(lambda r:download(root,r),rows))
    (root/"download.json").write_text(json.dumps(dict(revision=REV,seconds=time.monotonic()-start,files=files),indent=2))
