"""Exercise missing truth, bad registration and leakage on the actual six published D snapshots."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from cfsd.enhance.frames import read_json, write_json
from cfsd.enhance.heldout import compare


def check(package, build, recording, reference, output):
    with TemporaryDirectory() as tmp:
        area = Path(tmp)
        truth = area/"evaluation"
        truth.mkdir()
        index = read_json(reference/"index.json")
        rows = index["views"][:2]
        rows[0]["K"][0][2] += .5
        rows[1]["exposure_ns"] = str(int(rows[1]["exposure_ns"])-1)
        index["views"] = rows
        write_json(truth/"index.json", index)
        compare(package, build, recording, truth, area/"qualitative")
        result = read_json(area/"qualitative/index.json")["views"]
        reasons = sorted(r["reason"] for r in result if r["status"]=="qualitative" and "metrics" not in r)
        expected = sorted(["no_reference"]*16 + ["projection_mismatch","exposure_or_clock_mismatch"])
        if reasons != expected:
            raise AssertionError(reasons)
        rows[0]["camera_id"] = "front"
        write_json(truth/"index.json", index)
        try:
            compare(package, build, recording, truth, area/"leak")
        except ValueError as exc:
            error = str(exc)
        else:
            raise AssertionError("mapping camera was accepted as a held-out camera")
        if error != "held-out identity overlaps mapping inputs" or (area/"leak").exists():
            raise AssertionError(error)
        write_json(output, dict(qualitative={k:reasons.count(k) for k in sorted(set(reasons))},
                                mapping_camera_rejected=error, partial_output=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("package","build","recording","reference","output"):
        p.add_argument(name,type=Path)
    check(**vars(p.parse_args()))
