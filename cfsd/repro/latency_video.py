"""Align two independently recorded DIY operations to the first source batch."""

import argparse
import csv
import json
import subprocess
from pathlib import Path

from .__main__ import REPO, read_json, write_json
from .offline import digest


def source_timing(case):
    source = case["input"]
    if source["source"] == "synthetic":
        return 30., (9., 19.)
    length = source.get("source_nominal_duration_ns") or source["exposure_span_ns"]
    return int(length) / 1e9, None


def trial(root):
    suite = read_json(root / "demo.json")
    case, = suite["cases"]
    path = root / case["case"] / "video"
    media = read_json(path / "video.json")
    asset = path / "operation.mp4"
    if (case["status"] != "passed" or media["status"] != "passed"
            or digest(asset) != media["video_sha256"] or not suite["settings"]["record_operation"]):
        raise ValueError("Both inputs must be passing separate operation recordings")
    start = float(media["source_start_video_ms"]) / 1000
    remaining = float(media["duration_s"]) - start
    first_geometry = case["latency"]["rendered"][0]["drawn_since_start_ms"] / 1000
    length, _ = source_timing(case)
    if not -first_geometry < start < length or remaining < length:
        raise ValueError("Operation recording does not cover the source window")
    return suite, case, asset, start, remaining


def panel(index, start, padding, delay, case):
    gap = max(0, -start)
    length, turn = source_timing(case)
    label = "Synthetic sensor source" if turn is not None else "Real sensor source"
    action = ("drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:text='Turn interval 9-19 s':"
              "x=409:y=31:fontsize=14:fontcolor=0xffd67d:enable='between(t,9,19)'," if turn else "")
    return (f"[{index}:v]trim=start={max(0, start):.6f},setpts=PTS-STARTPTS,fps=24,"
            f"tpad=start_duration={gap:.6f}:color=0x10202b:stop_mode=clone:stop_duration={padding:.6f},"
            "scale=640:448,"
            "pad=640:500:0:52:color=0x10202b,"
            f"drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:text='{delay:,} ms added one-way sensor delay':x=14:y=7:fontsize=20:fontcolor=white,"
            f"drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:text='{label}':x=14:y=31:fontsize=14:fontcolor=white,"
            "drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:timecode='00\\:00\\:00\\:00':timecode_rate=24:x=193:y=31:fontsize=14:fontcolor=white,"
            f"{action}"
            "drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:text='Input ended / catch-up':x=400:y=31:fontsize=14:fontcolor=0xffd67d:"
            f"enable='gte(t,{length:.6f})',"
            "drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:text='Waiting for the first browser capture':"
            f"x=14:y=75:fontsize=16:fontcolor=white:enable='lt(t,{gap:.6f})'"
            f"[v{index}]")


def compose(normal, delayed, out):
    left, right = trial(normal), trial(delayed)
    if (left[0]["peers"] != right[0]["peers"] or
            left[1]["input"]["prefix_sha256"] != right[1]["input"]["prefix_sha256"] or
            left[1]["index_sha256"] != right[1]["index_sha256"]):
        raise ValueError("The recordings use different peers, source routes or published geometry")
    rendering = ("dpr", "viewport", "voxel", "d_point_limit", "d_sample_limit", "pace")
    if any(left[0]["settings"][key] != right[0]["settings"][key] for key in rendering):
        raise ValueError("The recordings use different rendering or point-count settings")
    for key in ("warm_export", "history_during_input"):
        if left[0]["settings"].get(key) != right[0]["settings"].get(key):
            raise ValueError("The recordings use different export or operation settings")
    delays = [record[1]["latency"]["added_delay_ms"] for record in (left, right)]
    if delays[0] != 0 or delays[1] <= 0:
        raise ValueError("Expected a zero-delay reference and one delayed run")
    align_end = max(left[4], right[4])
    filters = ";".join([panel(i, record[3], align_end - record[4] + .2, delay, record[1])
                        for i, (record, delay) in enumerate(zip((left, right), delays))]
                       + ["[v0][v1]hstack=inputs=2[out]"])
    target = out / "delay-comparison.mp4"
    with (out / "ffmpeg.log").open("wb") as log:
        subprocess.run([
            "ffmpeg", "-hide_banner", "-nostdin", "-i", str(left[2]), "-i", str(right[2]),
            "-filter_complex_threads", "2", "-filter_complex", filters, "-map", "[out]",
            "-t", f"{align_end:.6f}", "-an", "-c:v", "libx264", "-threads", "2",
            "-pix_fmt", "yuv420p", "-color_range", "tv", "-movflags", "+faststart", str(target),
        ], check=True, stdout=log, stderr=subprocess.STDOUT, timeout=120)
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(target), "-f", "null", "-"],
                   check=True, timeout=30)
    with (out / "events.csv").open("w", newline="") as handle:
        columns = ("delay_ms", "event", "video_aligned_ms", "geometry_cutoff_ns", "rgb_frame")
        rows = csv.writer(handle, lineterminator="\n")
        rows.writerow(columns)
        for record, delay in zip((left, right), delays):
            case = record[1]
            drawn = case["latency"]["rendered"]
            length, turn = source_timing(case)
            marks = [("source_started", 0), ("source_ended", round(length * 1000, 3))]
            if turn:
                marks[1:1] = [("source_turn_start", turn[0] * 1000), ("source_turn_end", turn[1] * 1000)]
            for label, elapsed in marks:
                rows.writerow([delay, label, elapsed, "", ""])
            for i, item in enumerate(drawn):
                label = "first_visible" if not i else "final_visible" if i == len(drawn) - 1 else "geometry_visible"
                rows.writerow([delay, label, item["drawn_since_start_ms"],
                               item["geometry_cutoff_ns"], item["displayed_rgb_id"]])
            op = case["history_operation"]
            if "pause_since_source_origin_ms" in op:
                rows.writerow([delay, "pause_live", op["pause_since_source_origin_ms"], "", ""])
            for label, field in (("historical_side_press", "press_since_source_origin_ms"),
                                 ("historical_side_visible", "draw_since_source_origin_ms")):
                rows.writerow([delay, label, op[field], op["side"]["geometry_cutoff_ns"], op["side"]["frame_id"]])
            rows.writerow([delay, "resume_live", op["resume_since_source_origin_ms"], "", ""])
            if "resume_visible_since_source_origin_ms" in op:
                last = drawn[-1]
                rows.writerow([delay, "resume_visible", op["resume_visible_since_source_origin_ms"],
                               last["geometry_cutoff_ns"], last["displayed_rgb_id"]])
    return {
        "status": "passed", "video_sha256": digest(target), "events_sha256": digest(out / "events.csv"),
        "source_sha256": left[1]["input"]["prefix_sha256"], "geometry_index_sha256": left[1]["index_sha256"],
        "panels": [{"delay_ms": delay, "local_recording_sha256": digest(record[2]),
                    "trim_seconds_before_first_send": max(0, record[3]),
                    "browser_capture_gap_seconds": max(0, -record[3]), "unaltered_source_speed": 1.0}
                   for record, delay in zip((left, right), delays)],
        "peer_shas": left[0]["peers"], "video_end_seconds": align_end,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("normal", "delayed", "out"):
        parser.add_argument("--" + name, type=lambda s: Path(s).resolve(), required=True)
    args = parser.parse_args()
    if any(args.out.is_relative_to(parent) for parent in (REPO, args.normal, args.delayed)):
        parser.error("Use a fresh private output directory outside the input and checkout")
    args.out.mkdir(parents=True)
    try:
        result = compose(args.normal, args.delayed, args.out)
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        result = {"status": "failed", "error": str(error)}
    write_json(args.out / "pair.json", result)
    print(json.dumps(result))
    return int(result["status"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
