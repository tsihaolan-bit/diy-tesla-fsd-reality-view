"""Run the compiled primary-ray SR guide against controlled primary hits on the CPU."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from check_guides import run

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("shaders", type=Path, help="shaders directory of the capture-patched renderer")
parser.add_argument("--slangc", default="slangc")
parser.add_argument("--cxx", default="c++")


def main():
    args = parser.parse_args()
    cases = [
        ("same surface", 0, False, 0), ("camera translation", 2, False, 0),
        ("vehicle translation", -4, False, 7), ("vehicle yaw", 32/9, False, 7),
        ("occluder", 0, True, 0), ("changed owner", 0, True, 0),
        ("skipped frame", 0, True, 0), ("off screen", 320, True, 0),
        ("sky ignores translation", 0, False, -1), ("partial transmittance", 0, True, -2),
        ("new track", -4, True, 7), ("vehicle disocclusion", -4, True, 7),
        ("vehicle 3% depth jump", -4, True, 7), ("static 3% depth variance", 0, False, 0),
        ("previous vehicle at fractional tap", 0, True, 0),
    ]
    rows = run(args.slangc, args.cxx, Path(__file__).with_name("ray_cases.slang"),
               [args.shaders], len(cases))
    for i, (name, vx, reject, owner) in enumerate(cases):
        depth = 1 if i in (8, 9) else 0.9
        expected = [vx, 0, int(reject), depth, 0 if depth == 1 else 10, owner, 1]
        if any(abs(a-b)>0.0001 for a,b in zip(rows[i], expected)):
            raise AssertionError(f"{name}: {rows[i]} expected {expected}")
    print(f"{len(cases)} primary-ray per-pixel cases passed")


if __name__ == "__main__":
    main()
