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
window.aSideView = async ({ bundle, id, angle, split, lock }) => {
  const b = window.diyObserverBridge;
  if (!b.ready()) throw new Error('Viewer not ready');
  if (id !== b.info().snapshot) {
    await b.stageCutoff(bundle, id, 0, () => true);
    b.activateCutoff(id);
  }
  await b.prepareFrame(0);
  b.activateFrame(0);
  renderer.setAnimationLoop(null);
  if (lock) {
    const asLocal = ([x,y,z]) => toLocal(new THREE.Vector3(x,z,-y), new THREE.Vector3()).toArray();
    b.retainCameraPose('side', {eye: asLocal(lock.eye_world_flu), target: asLocal(lock.target_world_flu)});
  } else {
    preset('side', 0);
  }
  if (angle) {
    camera.position.sub(controls.target).applyAxisAngle(UP, angle).add(controls.target);
    camera.lookAt(controls.target);
  }
  camera.updateMatrixWorld();
  scene.updateMatrixWorld(true);
  scene.background = new THREE.Color(0x263341);
  spark.autoUpdate = false;
  const meshes = world.children.filter(node => node instanceof SplatMesh && node !== objMesh && node.visible);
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
  const currentAllocation = spark.display.mapping.find(entry => entry.node === objMesh)?.count || 0;
  const current = currentAllocation ? Math.min(objCache.get(objShown)?.es?.numSplats || 0, objCap) : 0;
  const pixels = {combined};
  if (split) {
    car.visible = false;
    pixels.geometry = draw();
    if (current) {
      objMesh.visible = false;
      await spark.update({ scene, camera });
      await settle();
      pixels.static = draw();
      objMesh.visible = true;
      for (const mesh of meshes) mesh.visible = false;
      await spark.update({ scene, camera });
      await settle();
      pixels.current = draw();
      for (const mesh of meshes) mesh.visible = true;
    }
    car.visible = true;
    spark.visible = false;
    pixels.ego = draw();
    spark.visible = true;
  }
  return {info, matrix, projection, visibleCarChildren, sceneSparks, mapping, pixels,
    attachedVisibleMaps: meshes.length, attachedPoints: meshes.map(mesh => mesh.numSplats), current, currentAllocation,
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
        if args.lock and (source["scene_id"] != args.lock["scene"] or args.lock["snapshots"][name] != source_sha):
            raise ValueError(f"Camera lock does not match the original {name} map")
        points = source["static_points"]
        export = {"obj_cap": 0}
        current_sha, current_asset = None, None
        snapshot_id = source["snapshot_id"]
        if args.replacement:
            updated = args.replacement / name
            candidate = read_json(updated / "source.json")
            repaired = read_json(updated / "timeline.json")
            if (candidate["scene_id"] != source["scene_id"] or candidate["observation_cutoff_ns"] != cutoff or
                    candidate["current_frames"] != source["current_frames"] or digest(updated / "originals/c00.png") != frame_sha):
                raise ValueError("Replacement changes source frame, RGB or observation cutoff")
            cloud = updated / "static.spz"
            points = candidate["static_points"]
            snapshot_id = candidate["snapshot_id"]
            if repaired["n_static"] != points or repaired["obj_cap"] != candidate["dynamic_points"]:
                raise ValueError("Replacement timeline does not match layer inventory")
            if repaired["obj_cap"]:
                current_asset = repaired["frames"][0]["objects"]
                if current_asset != "objects/f00000.spz":
                    raise ValueError("Unexpected current object asset path")
                (bundle / "objects").mkdir()
                shutil.copyfile(updated / current_asset, bundle / current_asset)
                current_sha = digest(bundle / current_asset)
                export = {key: repaired[key] for key in ("obj_cap", "obj_sigma")}
        shutil.copyfile(raw, bundle / "current.png")
        shutil.copyfile(cloud, bundle / "static.spz")
        transform = np.asarray(frame["T_we"])
        frame_entry = {"t": 0, "T_we": transform.ravel().tolist(), "front": "current.png",
                       "ground": float(transform[2, 3]) - float(frame["T_ego_camera"][2][3]) - 1.1}
        if current_asset:
            frame_entry["objects"] = current_asset
        write_json(bundle / "timeline.json", {"title": snapshot_id, "static": "static.spz", "frames": [frame_entry],
            "n_static": points, **export, "bounds": [[-80, -80, -20], [200, 80, 30]]})
        specs.append({"snapshot_id": snapshot_id, "bundle": name, "frame_index": 0})
        records.append({"name": name, "snapshot_id": snapshot_id, "reference_snapshot": source["snapshot_id"],
            "bundle": i, "points": points, "current_points": export["obj_cap"], "current_sha256": current_sha,
            "cutoff_ns": cutoff, "spz_sha256": digest(cloud), "reference_spz_sha256": source_sha,
            "frame_id": frame["frame_id"], "exposure_ns": frame["timestamp_ns"], "rgb_sha256": frame_sha,
            "vehicle_pose": frame["T_we"], "source_camera_pose": (transform @ np.asarray(frame["T_ego_camera"])).tolist(),
            "source_resolution": [frame["image_width"], frame["image_height"]],
            "canvas": args.lock["canvas"] if args.lock else [frame["image_width"], frame["image_height"]]})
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
                           "angle": angle, "split": split, "lock": args.lock})
    info = result["info"]
    if (info["snapshot"] != record["snapshot_id"] or info["staticSplats"] != record["points"] or
            result["attachedVisibleMaps"] != 1 or result["sceneSparks"] != 1 or
            result["attachedPoints"] != [record["points"]] or not result["visibleCarChildren"] or
            result["current"] != record["current_points"] or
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
    if result["canvas"] != record["canvas"]:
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
        if "current" in images:
            result["pixels"].update(current_support=int(np.any(images["current"] != bg, axis=2).sum()),
                current_visible=int(np.any(geometry != images["static"], axis=2).sum()))
            if not result["pixels"]["current_support"] or not result["pixels"]["current_visible"]:
                raise ValueError(f"The measured current vehicle layer did not draw at {label}")
        if not all(result["pixels"][key] for key in ("map_support", "ego_layer_support", "ego_visible", "map_outside_ego")):
            raise ValueError(f"Empty mapped scene or ego vehicle at {label}")
    result.update(label=label, snapshot=record["snapshot_id"], cutoff_ns=record["cutoff_ns"],
        frame_id=record["frame_id"], exposure_ns=record["exposure_ns"], spz_sha256=record["spz_sha256"])
    return result


def paired(out, first, other, before=None):
    if (first["matrix"], first["projection"], first["car_matrix"]) != (other["matrix"], other["projection"], other["car_matrix"]):
        raise ValueError(f"Side pose changed for {first['label']} and {other['label']}")
    name = "combined"
    first_path = (before or out) / "png" / f"{first['label']}-{name}.png"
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
        left = args.out / record["name"] / "current.png"
        if args.before:
            left = args.before / "png" / f"{event['label']}-combined.png"
        with Image.open(left) as raw, Image.open(png) as side:
            raw.thumbnail((w, h), Image.Resampling.LANCZOS)
            canvas.paste(raw, ((w-raw.width)//2, 52+(h-raw.height)//2))
            canvas.paste(side, (w, 52))
        draw = ImageDraw.Draw(canvas)
        left_label = "Original static map (same side)" if args.before else "Source front"
        draw.text((12, 12), f"{left_label} | {event['frame_id']} | {event['exposure_ns']} ns", font=title, fill="#ffffff")
        group = "side-moving" if event["label"].startswith("motion-") else event["label"]
        if record.get("current_points"):
            group = group.replace("resident-", "bundle-")
        draw.text((w + 12, 12), f"SwiftShader | {group} | {record['name']} | {event['spz_sha256'][:12]}", font=title, fill="#ffffff")
        if args.before and group != "side-moving":
            canvas.save(args.out / "png" / f"{event['label']}-before-after.png")
        first = stages / f"{len(inventory):04d}.png"
        canvas.save(first)
        canvas_sha, side_sha = digest(first), digest(png)
        for repeat in range(1 if group == "side-moving" else 12):
            target = stages / f"{len(inventory):04d}.png"
            if repeat:
                target.hardlink_to(first)
            inventory.append({"index": len(inventory), "operation": event["label"], "motion": group == "side-moving",
                              "canvas_png_sha256": canvas_sha, "side_png_sha256": side_sha})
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
              "snapshots": records, "events": [], "same_pose": [], "lock": args.lock}
    command = [sys.executable, "-B", "-m", "cfsd.viewer.serve", "--offline", "--a-package", args.package,
               "--library", library, "--port", "0"]
    try:
        with viewer_service(args.out, args.out, status, command=command) as origin, sync_playwright() as api:
            chrome = api.chromium.launch(executable_path=args.chromium, args=CHROMIUM_ARGS)
            baseline = {}
            for i, record in enumerate(records):
                page = chrome.new_page(viewport=dict(zip(("width", "height"), record["canvas"], strict=True)))
                attach(page, status, origin)
                page.route("**/favicon.ico", lambda route: route.fulfill(status=204))
                page.route("**/render/viewer3d.html?*", instrument)
                open_snapshot(page, origin, record, resident=False)
                event = draw_probe(page, args, record, f"single-{i}", split=True)
                status["events"].append(event)
                baseline[i] = event
                page.close()
            if not args.stills:
                page = chrome.new_page(viewport=dict(zip(("width", "height"), records[0]["canvas"], strict=True)))
                attach(page, status, origin)
                page.route("**/favicon.ico", lambda route: route.fulfill(status=204))
                page.route("**/render/viewer3d.html?*", instrument)
                resident = not any(record["current_points"] for record in records)
                status["switch_path"] = "resident" if resident else "bundle fallback for frame-bound objects"
                if resident:
                    open_snapshot(page, origin, records[0], resident=True)
                for i, label in ((0, "resident-first"), (1, "resident-middle"), (2, "resident-final"),
                                 (0, "history-first"), (2, "return-final")):
                    if not resident:
                        open_snapshot(page, origin, records[i], resident=False)
                    event = draw_probe(page, args, records[i], label, split=True)
                    status["events"].append(event)
                    status["same_pose"].append(paired(args.out, baseline[i], event))
                for step in range(12):
                    status["events"].append(draw_probe(page, args, records[2], f"motion-{step:02d}", angle=(step-5) * .025))
            chrome.close()
        if any(status[k] for k in ("errors", "request_failures", "external_requests")):
            raise ValueError("Unexpected request or browser diagnostic")
        if args.before:
            orig = {event["label"]: event for event in read_json(args.before / "side.json")["events"]}
            status["before_after"] = [paired(args.out, orig[event["label"]], event, before=args.before)
                                      for event in status["events"] if not event["label"].startswith("motion-")]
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
    parser.add_argument("--lock", type=lambda path: read_json(Path(path).resolve()))
    parser.add_argument("--before", type=lambda path: Path(path).resolve())
    parser.add_argument("--stills", action="store_true", help="capture only the three isolated views")
    args = parser.parse_args()
    if args.out.is_relative_to(REPO):
        parser.error("Use a fresh private output directory outside the checkout")
    args.out.mkdir(parents=True)
    run(args)


if __name__ == "__main__":
    main()
