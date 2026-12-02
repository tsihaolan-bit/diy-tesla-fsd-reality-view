"""Reproduce KITTI side-view artifacts with a fixed map and repeatable camera."""

import argparse
import base64
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlencode

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

from .__main__ import REPO, read_json, write_json
from .e2e import viewer_service
from .offline import digest
from .offline_browser import CHROMIUM_ARGS, attach, wait_until
from .road_compare import FONT, recorded_frames

CHECKPOINTS = ("s00000", "s00020", "s00040")
SIDE_PROBE = """
window.aSideView = async ({ bundle, id, angle, split }) => {
  const b = window.diyObserverBridge;
  if (!b.ready()) throw new Error('Viewer not ready');
  if (id !== b.info().snapshot) {
    await b.stageCutoff(bundle, id, 0, () => true);
    b.activateCutoff(id);
  }
  await b.prepareFrame(0);
  b.activateFrame(0);
  renderer.setAnimationLoop(null);
  preset('side', 0);
  if (angle) {
    camera.position.sub(controls.target).applyAxisAngle(UP, angle).add(controls.target);
    camera.lookAt(controls.target);
  }
  camera.updateMatrixWorld();
  scene.updateMatrixWorld(true);
  scene.background = new THREE.Color(0x263341);
  spark.autoUpdate = false;
  const meshes = world.children.filter(node => node instanceof SplatMesh && node.visible);
  const glContext = renderer.getContext();
  const deadline = performance.now() + 30000;
  const settle = async () => {
    while (spark.sorting || spark.updateTimeoutId !== undefined || spark.sortTimeoutId !== undefined) {
      if (performance.now() > deadline) throw new Error('Spark side-view sort did not settle');
      await new Promise(resolve => setTimeout(resolve, 16));
    }
  };
  await settle();
  await spark.update({ scene, camera });
  await settle();
  const draw = () => {
    renderer.render(scene, camera);
    glContext.finish();
    return renderer.domElement.toDataURL('image/png').split(',')[1];
  };
  const combined = draw();
  const info = b.info();
  const matrix = camera.matrixWorld.elements.slice();
  const projection = camera.projectionMatrix.elements.slice();
  const visibleCarChildren = car.children.filter(child => child.visible).length;
  const sceneSparks = scene.children.filter(node => node instanceof SparkRenderer && node.visible).length;
  const mapping = spark.display.mapping.map(entry => entry.count);
  const pixels = {combined};
  if (split) {
    car.visible = false;
    pixels.geometry = draw();
    car.visible = true;
    spark.visible = false;
    pixels.ego = draw();
    spark.visible = true;
  }
  return {info, matrix, projection, visibleCarChildren, sceneSparks, mapping, pixels,
    attachedVisibleMaps: meshes.length, attachedPoints: meshes.map(mesh => mesh.numSplats),
    canvas: [glContext.drawingBufferWidth, glContext.drawingBufferHeight],
    car_matrix: car.matrix.elements.slice(), time_ms: performance.now(), angle};
};
"""


def instrument(route):
    response = route.fetch()
    html = response.text()
    anchor = "boot().catch(fail);"
    if html.count(anchor) != 1:
        route.abort()
        raise ValueError("Pinned E source does not expose the side probe insertion point")
    route.fulfill(response=response, body=html.replace(anchor, SIDE_PROBE + "\n" + anchor))


def inputs(args):
    originals = {}
    if args.capture:
        frames, _ = recorded_frames(args.capture)
        originals = {row["frame_id"]: path for row, path, _ in frames}
    specs, records = [], []
    for i, name in enumerate(CHECKPOINTS):
        root = args.checkpoints / name
        source = read_json(root / "source.json")
        packet = read_json(root / "packet.json")
        frame, = packet["frames"]
        cutoff = source["observation_cutoff_ns"]
        raw = originals.get(frame["frame_id"], root / "originals/c00.png")
        frame_sha = digest(raw)
        if frame["rgb_sha256"] != frame_sha or int(frame["timestamp_ns"]) > int(cutoff):
            raise ValueError(f"Original exposure or cutoff mismatch for {name}")
        bundle = args.out / name
        bundle.mkdir()
        cloud = root / "static.spz"
        source_sha = digest(cloud)
        points = source["static_points"]
        if args.replacement:
            updated = args.replacement / name
            candidate = read_json(updated / "source.json")
            if candidate["snapshot_id"] != source["snapshot_id"] or candidate["observation_cutoff_ns"] != cutoff:
                raise ValueError("Replacement changes the snapshot identity or observation cutoff")
            cloud = updated / "static.spz"
            points = candidate["static_points"]
        shutil.copyfile(raw, bundle / "current.png")
        shutil.copyfile(cloud, bundle / "static.spz")
        transform = np.asarray(frame["T_we"])
        frame_entry = {"t": 0, "T_we": transform.ravel().tolist(), "front": "current.png",
                       "ground": float(transform[2, 3]) - float(frame["T_ego_camera"][2][3]) - 1.1}
        write_json(bundle / "timeline.json", {"title": source["snapshot_id"], "static": "static.spz", "frames": [frame_entry],
            "n_static": points, "obj_cap": 0, "bounds": [[-80, -80, -20], [200, 80, 30]]})
        specs.append({"snapshot_id": source["snapshot_id"], "bundle": name, "frame_index": 0})
        records.append({"name": name, "snapshot_id": source["snapshot_id"], "bundle": i, "points": points,
            "cutoff_ns": cutoff, "spz_sha256": digest(cloud), "reference_spz_sha256": source_sha,
            "frame_id": frame["frame_id"], "exposure_ns": frame["timestamp_ns"], "rgb_sha256": frame_sha,
            "vehicle_pose": frame["T_we"], "source_camera_pose": (transform @ np.asarray(frame["T_ego_camera"])).tolist(),
            "source_resolution": [frame["image_width"], frame["image_height"]]})
    path = args.out / "library.json"
    write_json(path, {"schema_version": "0.1", "scenes": [{"scene_id": source["scene_id"], "title": "Kitti side regressions",
        "scope": "offline_full_sequence", "source": "public_dataset", "snapshots": specs}]})
    return path, records


def open_snapshot(page, origin, record, resident):
    parameters = urlencode({"d": f"/bundles/{record['bundle']}", "quiet": 1, "resident": int(resident), "ground": 0,
                            "traffic": 0, "scope": "cutoff", "view": "side", "cut": 0, "dpr": 1, "car": 0, "play": 0})
    page.goto(origin + "render/viewer3d.html?" + parameters, wait_until="domcontentloaded", timeout=35000)
    wait_until(page, "() => window.__fsd?.ready && typeof window.aSideView === 'function'", timeout=45)


def draw_probe(page, args, record, label, *, angle=0.0, split=False):
    result = page.evaluate("args => window.aSideView(args)", {"bundle": record["bundle"], "id": record["snapshot_id"],
                           "angle": angle, "split": split})
    info = result["info"]
    if (info["snapshot"] != record["snapshot_id"] or info["staticSplats"] != record["points"] or
            result["attachedVisibleMaps"] != 1 or result["sceneSparks"] != 1 or
            result["attachedPoints"] != [record["points"]] or not result["visibleCarChildren"] or
            "SwiftShader" not in info["renderer"] or not info["activeSplats"] or info["errors"]):
        raise ValueError(f"Unexpected side geometry or vehicle at {label}: {info}")
    pixels = result.pop("pixels")
    files, images = {}, {}
    for layer, payload in pixels.items():
        target = args.out / "png" / f"{label}-{layer}.png"
        target.write_bytes(base64.b64decode(payload, validate=True))
        with Image.open(target) as image:
            images[layer] = np.asarray(image.convert("RGB"))
        files[layer] = digest(target)
    if result["canvas"] != record["source_resolution"]:
        raise ValueError(f"Drawing buffer changed at {label}")
    result["pixels"] = {"files_sha256": files}
    if split:
        combined, geometry, ego = (images[layer] for layer in ("combined", "geometry", "ego"))
        bg = ego[0, 0]
        map_support = np.any(geometry != bg, axis=2)
        car_support = np.any(ego != bg, axis=2)
        result["pixels"].update(map_support=int(map_support.sum()), ego_layer_support=int(car_support.sum()),
            ego_visible=int((np.any(combined != geometry, axis=2) & car_support).sum()),
            map_outside_ego=int((map_support & ~car_support).sum()))
        if not all(result["pixels"][key] for key in ("map_support", "ego_layer_support", "ego_visible", "map_outside_ego")):
            raise ValueError(f"Empty mapped scene or ego vehicle at {label}")
    result.update(label=label, snapshot=record["snapshot_id"], cutoff_ns=record["cutoff_ns"],
        frame_id=record["frame_id"], exposure_ns=record["exposure_ns"], spz_sha256=record["spz_sha256"])
    return result


def paired(out, first, other):
    if (first["matrix"], first["projection"], first["car_matrix"]) != (other["matrix"], other["projection"], other["car_matrix"]):
        raise ValueError(f"Side pose changed for {first['label']} and {other['label']}")
    name = "combined"
    first_path = out / "png" / f"{first['label']}-{name}.png"
    other_path = out / "png" / f"{other['label']}-{name}.png"
    with Image.open(first_path) as a, Image.open(other_path) as b:
        affected = int(np.any(np.abs(np.asarray(a, dtype=np.int16) - np.asarray(b, dtype=np.int16)) > 2, axis=2).sum())
    return {"reference": first["label"], "comparison": other["label"], "matching_encoded_png": digest(first_path) == digest(other_path),
            "pixels_over_two_levels": affected, "canvas_pixels": first["canvas"][0] * first["canvas"][1]}


def movie(args, records, operations):
    stages = args.out / "movie"
    stages.mkdir()
    title = ImageFont.truetype(FONT, 20)
    by_id = {record["snapshot_id"]: record for record in records}
    inventory = []
    for event in operations:
        record = by_id[event["snapshot"]]
        png = args.out / "png" / f"{event['label']}-combined.png"
        w, h = event["canvas"]
        canvas = Image.new("RGB", (2 * w, h + 52), "#192631")
        with Image.open(args.out / record["name"] / "current.png") as raw, Image.open(png) as side:
            canvas.paste(raw, (0, 52))
            canvas.paste(side, (w, 52))
        draw = ImageDraw.Draw(canvas)
        draw.text((12, 12), f"Source front | {event['frame_id']} | {event['exposure_ns']} ns", font=title, fill="#ffffff")
        group = "side-moving" if event["label"].startswith("motion-") else event["label"]
        draw.text((w + 12, 12), f"SwiftShader | {group} | {record['name']} | {event['spz_sha256'][:12]}", font=title, fill="#ffffff")
        for _ in range(1 if group == "side-moving" else 12):
            target = stages / f"{len(inventory):04d}.png"
            canvas.save(target)
            inventory.append({"index": len(inventory), "operation": event["label"], "motion": group == "side-moving",
                              "canvas_png_sha256": digest(target), "side_png_sha256": digest(png)})
    video = args.out / "side-regression.mp4"
    ffmpeg = ["ffmpeg", "-nostdin", "-v", "error", "-threads", "1"]
    subprocess.run([*ffmpeg, "-framerate", "12", "-i", str(stages / "%04d.png"),
                    "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:v", "libx264",
                    "-threads", "1", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(video)], check=True, timeout=90)
    hashes = subprocess.check_output([*ffmpeg, "-i", str(video), "-f", "framemd5", "-"], text=True, timeout=45)
    decoded = [row.split(",") for row in hashes.splitlines() if not row.startswith("#")]
    for entry, row in zip(inventory, decoded, strict=True):
        entry.update(pts=int(row[2]), decoded_md5=row[-1].strip())
    if len({x["decoded_md5"] for x in inventory if x["motion"]}) != sum(x["motion"] for x in inventory):
        raise ValueError("The scripted moving camera contains an identical decoded frame")
    return {"video_sha256": digest(video), "fps": 12, "frames": inventory}


def run(args):
    library, records = inputs(args)
    (args.out / "png").mkdir()
    peers = args.out / "peers"
    peers.mkdir()
    (peers / "E").symlink_to(args.viewer, target_is_directory=True)
    status = {"status": "failed", "stages": {}, "errors": [], "request_failures": [], "external_requests": [],
              "snapshots": records, "events": [], "same_pose": []}
    command = [sys.executable, "-B", "-m", "cfsd.viewer.serve", "--offline", "--a-package", args.package,
               "--library", library, "--port", "0"]
    try:
        with viewer_service(args.out, args.out, status, command=command) as origin, sync_playwright() as api:
            chrome = api.chromium.launch(executable_path=args.chromium, args=CHROMIUM_ARGS)
            baseline = {}
            for i, record in enumerate(records):
                page = chrome.new_page(viewport=dict(zip(("width", "height"), record["source_resolution"], strict=True)))
                attach(page, status, origin)
                page.route("**/favicon.ico", lambda route: route.fulfill(status=204))
                page.route("**/render/viewer3d.html?*", instrument)
                open_snapshot(page, origin, record, resident=False)
                event = draw_probe(page, args, record, f"single-{i}", split=True)
                status["events"].append(event)
                baseline[i] = event
                page.close()
            page = chrome.new_page(viewport=dict(zip(("width", "height"), records[0]["source_resolution"], strict=True)))
            attach(page, status, origin)
            page.route("**/favicon.ico", lambda route: route.fulfill(status=204))
            page.route("**/render/viewer3d.html?*", instrument)
            open_snapshot(page, origin, records[0], resident=True)
            for i, label in ((0, "resident-first"), (1, "resident-middle"), (2, "resident-final"),
                             (0, "history-first"), (2, "return-final")):
                event = draw_probe(page, args, records[i], label, split=True)
                status["events"].append(event)
                status["same_pose"].append(paired(args.out, baseline[i], event))
            for step in range(12):
                status["events"].append(draw_probe(page, args, records[2], f"motion-{step:02d}", angle=(step-5) * .025))
            chrome.close()
        if any(status[k] for k in ("errors", "request_failures", "external_requests")):
            raise ValueError("Unexpected request or browser diagnostic")
        status["movie"] = movie(args, records, status["events"])
        status["status"] = "passed"
    except Exception as error:
        status["failure"] = str(error)
        raise
    finally:
        write_json(args.out / "side.json", status)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("checkpoints", "viewer", "package", "out", "replacement", "capture"):
        parser.add_argument("--" + name, required=name not in ("replacement", "capture"),
                            type=lambda item: Path(item).resolve())
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    args = parser.parse_args()
    if args.out.is_relative_to(REPO):
        parser.error("Use a fresh private output directory outside the checkout")
    args.out.mkdir(parents=True)
    run(args)


if __name__ == "__main__":
    main()
