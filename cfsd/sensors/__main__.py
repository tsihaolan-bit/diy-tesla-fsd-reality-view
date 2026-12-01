"""Build and validate DIY sensor rigs and exchange results on CPU."""

import argparse
import json
from pathlib import Path
import sys

from .fixtures import legacy_calibration, make_fixture
from .results import normalize_result, validate_c_view, validate_result
from .rig import export_capture
from .validate import validate_capture


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    fixture = commands.add_parser("fixture")
    fixture.add_argument("--mode", choices=("single", "multi"), required=True)
    fixture.add_argument("--output", type=Path, required=True)
    legacy = commands.add_parser("legacy-calibration")
    legacy.add_argument("--profile", choices=("legacy-b", "legacy-d"), required=True)
    legacy.add_argument("--output", type=Path, required=True)
    build = commands.add_parser("build")
    build.add_argument("--manifest", type=Path, required=True)
    build.add_argument("--calibration", type=Path, required=True)
    build.add_argument("--output", type=Path, required=True)
    build.add_argument("--max-skew-ns", type=int, default=50_000_000)
    check = commands.add_parser("validate-capture")
    check.add_argument("--data", type=Path, required=True)
    check.add_argument("--load-rig", action="store_true")
    normalize = commands.add_parser("normalize-result")
    normalize.add_argument("--result", type=Path, required=True)
    normalize.add_argument("--snapshot", type=Path, required=True)
    normalize.add_argument("--output", type=Path, required=True)
    normalize.add_argument("--content-kind", choices=("ai_repair", "ai_completion"))
    normalize.add_argument("--source-frame", action="append")
    result = commands.add_parser("validate-result")
    result.add_argument("--result", type=Path, required=True)
    result.add_argument("--snapshot", type=Path, required=True)
    c_view = commands.add_parser("validate-c-view")
    c_view.add_argument("--view", type=Path, required=True)
    args = parser.parse_args()

    try:
        if args.command == "fixture":
            make_fixture(args.output, args.mode)
            summary = {"capture": str(args.output / "capture.json"),
                       "calibration": str(args.output / "calibration.json")}
        elif args.command == "legacy-calibration":
            legacy_calibration(args.profile, args.output)
            summary = {"calibration": str(args.output), "provenance": "synthetic_fixture"}
        elif args.command == "build":
            summary = export_capture(args.manifest, args.calibration, args.output, args.max_skew_ns)
        elif args.command == "validate-capture":
            summary = validate_capture(args.data, run_loader=args.load_rig)
        elif args.command == "normalize-result":
            summary = normalize_result(args.result, args.snapshot, args.output,
                                       kind=args.content_kind, source_ids=args.source_frame)
        elif args.command == "validate-result":
            summary = validate_result(args.result, args.snapshot)
        else:
            summary = validate_c_view(args.view)
    except (ValueError, OSError, KeyError, TypeError, IndexError, ImportError) as exc:
        print(f"cfsd.sensors: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
