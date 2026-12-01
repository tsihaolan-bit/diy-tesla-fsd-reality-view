import argparse
from pathlib import Path

from .pipeline import build, export, publish


def main():
    parser = argparse.ArgumentParser(
        description="Build causal geometry or export existing snapshots to web SPZ"
    )
    subs = parser.add_subparsers(dest="command", required=True)
    b = subs.add_parser("build")
    b.add_argument(
        "input", type=Path, help="rig observations sidecar or old B fixture manifest"
    )
    b.add_argument("--cutoff-ns", type=int)
    b.add_argument("--voxel", type=float, default=0.045)
    b.add_argument("--max-skew-ns", type=int, default=50_000_000)
    b.add_argument("--front-camera")
    b.add_argument("--key-every", type=int, default=1)
    e = subs.add_parser("export")
    e.add_argument("build", type=Path)
    for p in (b, e):
        p.add_argument("output", type=Path)
    a = parser.parse_args()
    if a.command == "build":
        publish(
            build,
            a.output,
            a.input,
            cutoff=a.cutoff_ns,
            voxel=a.voxel,
            max_skew=a.max_skew_ns,
            front_camera=a.front_camera, key_every=a.key_every,
        )
    else:
        publish(export, a.output, a.build)


if __name__ == "__main__":
    main()
