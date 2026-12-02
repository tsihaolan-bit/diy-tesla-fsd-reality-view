"""Materialize the pinned offline viewer modules beside the archive page."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen


def install(folder):
    folder.mkdir(parents=True,exist_ok=True)
    lock=json.loads(Path(__file__).with_name("archive_vendor.json").read_bytes())
    for name,asset in lock.items():
        path=folder/name
        if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest()==asset["sha256"]:
            continue
        with urlopen(asset["url"],timeout=45) as response:
            data=response.read(asset["bytes"]+1)
        if len(data)!=asset["bytes"] or hashlib.sha256(data).hexdigest()!=asset["sha256"]:
            raise ValueError(f"Unexpected viewer asset: {name}")
        path.write_bytes(data)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    install(parser.parse_args().folder)
