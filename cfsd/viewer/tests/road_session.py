"""Replay a single-camera measured road Rig with a session origin covering RGB and depth."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from cfsd.geometry.inputs import read, write
from cfsd.geometry.packets import packets
from cfsd.geometry.session import apply


def replay(rig, out):
    with TemporaryDirectory() as temp:
        for path in packets(rig, Path(temp)):
            packet = read(path)
            if packet["sequence"] == 0:
                fields = ("timestamp_ns", "depth_timestamp_ns", "valid_timestamp_ns")
                origin = min(int(frame[key]) for frame in packet["frames"] for key in fields if key in frame)
                origin = str(min(origin, int(packet["header"]["origin_ns"])))
            packet["header"]["origin_ns"] = origin
            if packet["sequence"] % 8 == 0:
                packet["keyframe"] = True
            write(path, packet)
            apply(out, path, voxel=.12, samples=20000, points=35000)
    print((out / "latest/event.json").read_text(), end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rig", type=Path)
    parser.add_argument("out", type=Path)
    replay(**vars(parser.parse_args()))
