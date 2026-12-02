"""Capture calibrated CAM02 images from the pinned Spark bundle and resident renderers."""

import argparse
import base64
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlencode

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

from .__main__ import REPO, read_json, write_json
from .e2e import viewer_service
from .offline import digest
from .offline_browser import CHROMIUM_ARGS, attach, wait_until
from .road_compare import CROPS, FONT, HEIGHT, WIDTH, recorded_frames

POSE_INSTRUMENT = """
window.aCamera = async (input) => {
  if (!dbg.ready || !spark) throw new Error('Spark is not initialized');
  renderer.setAnimationLoop(null);
  car.visible = false;
  scene.background = new THREE.Color(0x000000);
  camera.matrixAutoUpdate = false;
  camera.matrix.set(...input.camera);
  camera.matrix.decompose(camera.position, camera.quaternion, camera.scale);
  camera.matrixWorldNeedsUpdate = true;
  camera.updateMatrixWorld(true);
  const [fx, fy, cx, cy] = input.projection;
  const n = .1, f = 3000;
  camera.projectionMatrix.makePerspective(-cx*n/fx, (input.width-cx)*n/fx,
      cy*n/fy, -(input.height-cy)*n/fy, n, f);
  camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();
  spark.autoUpdate = false;
  const deadline = performance.now() + 30000;
  const settle = async () => {
    while (spark.sorting || spark.updateTimeoutId !== undefined || spark.sortTimeoutId !== undefined) {
      if (performance.now() > deadline) throw new Error('Spark calibrated-camera sort did not settle');
      await new Promise(resolve => setTimeout(resolve, 16));
    }
  };
  await settle();
  await spark.update({ scene, camera });
  await settle();
  renderer.render(scene, camera);
  const gl = renderer.getContext();
  gl.finish();
  const debug = gl.getExtension('WEBGL_debug_renderer_info');
  return {renderer: debug && gl.getParameter(debug.UNMASKED_RENDERER_WEBGL),
          width: gl.drawingBufferWidth, height: gl.drawingBufferHeight,
          points: dbg.nStatic, active: spark.activeSplats,
          resident: window.diyObserverBridge.info().resident_meshes || 0,
          png: renderer.domElement.toDataURL('image/png').split(',')[1],
          pose: camera.matrix.elements, projection: camera.projectionMatrix.elements};
};
"""


def instrument(route):
    response = route.fetch()
    text = response.text()
    boot = "boot().catch(fail);"
    if text.count(boot) != 1:
        route.abort()
        raise ValueError("Pinned E renderer does not expose the calibrated probe insertion point")
    route.fulfill(response=response, body=text.replace(boot, POSE_INSTRUMENT + "\n" + boot))


def take_views(args, name, bundle, viewer, resident, frames):
    arm = args.out / name
    arm.mkdir()
    (arm / "views").mkdir()
    (arm / "peers").mkdir()
    (arm / "peers/E").symlink_to(viewer, target_is_directory=True)
    cmd = [sys.executable, "-B", "-m", "cfsd.viewer.serve", "--bundle", bundle, "--offline",
           "--a-package", args.package, "--port", "0"]
    output = {"status": "incomplete", "frames": [], "errors": [], "request_failures": [], "external_requests": [], "stages": {},
              "map_sha256": digest(bundle / "static.spz"), "requested_resident": resident}
    source_to_three = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]])
    gl_to_cv = np.diag([1, -1, -1, 1])
    try:
        with viewer_service(arm, arm, output, command=cmd) as origin, sync_playwright() as api:
            chrome = api.chromium.launch(executable_path=args.chromium, args=CHROMIUM_ARGS)
            output["chromium"] = chrome.version
            page = chrome.new_page(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
            attach(page, output, origin)
            page.route("**/favicon.ico", lambda route: route.fulfill(status=204))
            page.route("**/render/viewer3d.html?*", instrument)
            query = urlencode({"d": "/bundles/0", "car": 0, "traffic": 0, "ground": 0,
                               "play": 0, "dpr": 1, "quiet": 1, "resident": int(resident)})
            page.goto(origin + "render/viewer3d.html?" + query, wait_until="domcontentloaded", timeout=35000)
            wait_until(page, "() => window.__fsd?.ready && typeof window.aCamera === 'function'", timeout=65)
            for row, photo, subset in frames:
                K = row["K"]
                transform = source_to_three @ np.asarray(row["T_source_world_camera"]) @ gl_to_cv
                can = page.evaluate("input => window.aCamera(input)", {"camera": transform.flatten().tolist(),
                    "projection": [K[0][0], K[1][1], K[0][2] + .5, K[1][2] + .5], "width": WIDTH, "height": HEIGHT})
                actual = np.asarray(can["pose"]).reshape((4, 4), order="F")
                if not np.allclose(actual, transform, atol=1e-7) or (can["width"], can["height"]) != (WIDTH, HEIGHT):
                    raise ValueError("Displayed pose or native drawing buffer differs from the source")
                if can["points"] != 48000 or bool(can["resident"]) != resident or not can["active"]:
                    raise ValueError(f"Renderer or SPZ proof differs from the 48k arm: {can}")
                if "SwiftShader" not in can["renderer"]:
                    raise ValueError("Expected the declared CPU SwiftShader path")
                shot = arm / "views" / f"{row['source_index']:04d}.png"
                shot.write_bytes(base64.b64decode(can.pop("png"), validate=True))
                with Image.open(shot) as image:
                    count = int(np.count_nonzero(np.max(np.asarray(image.convert("RGB")), axis=2) > 1))
                if not count:
                    raise ValueError(f"No visible geometry at {row['frame_id']}")
                output["frames"].append({**can, "frame_id": row["frame_id"], "source_index": row["source_index"],
                    "rgb_ns": row["timestamp_ns"], "rgb_sha256": digest(photo), "png_sha256": digest(shot),
                    "visible_rgb_pixels": count, "subset": subset})
            chrome.close()
        if any(output[k] for k in ("errors", "request_failures", "external_requests")):
            raise ValueError("Browser recorded an error or an unexpected network request")
        output["status"] = "passed"
    except Exception as error:
        output.update(status="failed", error=str(error))
        raise
    finally:
        write_json(arm / "views.json", output)
    return output


def encode_grid(args, frames, arms):
    encoded, crops = args.out / "frames", args.out / "crops"
    encoded.mkdir()
    crops.mkdir()
    font = ImageFont.truetype(FONT, 22)
    notes = ImageFont.truetype(FONT, 19)
    labels = ("Original CAM02", "R6 final geometry | R6 bundle", "R7 seed | R6 bundle",
              "R6 final geometry | R7 resident", "R7 seed | R7 resident")
    hashes = []
    for order, (row, photo, subset) in enumerate(frames):
        index = row["source_index"]
        images = [Image.open(photo).convert("RGB")]
        images.extend(Image.open(args.out / name / "views" / f"{index:04d}.png").convert("RGB") for name in arms)
        grid = Image.new("RGB", (WIDTH * 3, (HEIGHT + 49) * 2), "#172536")
        draw = ImageDraw.Draw(grid)
        for panel, (image, label) in enumerate(zip(images, labels, strict=True)):
            x, y = panel % 3 * WIDTH, panel // 3 * (HEIGHT+49)
            grid.paste(image, (x, y+49))
            draw.text((x+12, y+11), label, font=font, fill="#f4f8ff")
        x, y = 2 * WIDTH, HEIGHT+49
        for j, label in enumerate((row["frame_id"], f"Source exposure {row['timestamp_ns']} ns", "Native CAM02 1242 x 375",
            "48,000 loaded points per geometry panel", "Offline full-clip final maps | no trained or generated layer",
            "CPU SwiftShader | 24 fps video encoding", "Black geometry areas have no visible splat contribution")):
            draw.text((x+18, y+30+34*j), label, font=notes, fill="#c3d4e8")
        for label, slot, box in CROPS:
            if index == slot:
                files = {}
                for i, (name, img) in enumerate(zip(("original", *arms), images, strict=True)):
                    target = crops / f"{label}-{name}.png"
                    img.crop(box).save(target)
                    files[name] = digest(target)
                    px, py = i % 3 * WIDTH, i // 3 * (HEIGHT + 49) + 49
                    x0, y0, x1, y1 = box
                    draw.rectangle((px+x0, py+y0, px+x1-1, py+y1-1), outline="#ffd476", width=2)
                hashes.append({"crop": label, "frame_id": row["frame_id"], "bounds": box, "sha256": files})
        grid.save(encoded / f"{order:04d}.png")
    from .road_compare import encode
    records = [{"rgb_ns": row["timestamp_ns"]} for row, _, _ in frames]
    video = encode(records, args.out)
    return video, hashes


def run(args):
    started = time.monotonic()
    frames, index = recorded_frames(args.capture)
    selection = {0, 25, 50} if args.smoke else {*range(0, 51, 6), 50}
    frames = [item for item in frames if item[0]["source_index"] in selection]
    left_path = args.old_spz
    right_path = args.new_seed / "static.spz"
    source = read_json(args.old_source)
    if source["static_points"] != 48000 or not np.allclose(source["T_source_world_local"], np.eye(4), atol=1e-7):
        raise ValueError("R6 final map does not share the sealed KITTI source transform and point count")
    bundle_roots = {}
    timeline = read_json(args.new_seed / "timeline.json")
    if timeline["n_static"] != 48000 or timeline["obj_cap"] != 0 or timeline["tracks"]:
        raise ValueError("Expected the published 48k static D seed")
    for ident, path in (("r6", left_path), ("d7", right_path)):
        bundle = args.out / f"bundle-{ident}"
        bundle.mkdir()
        shutil.copyfile(path, bundle / "static.spz")
        write_json(bundle / "timeline.json", {**timeline, "title": ident, "static": "static.spz"})
        bundle_roots[ident] = bundle
    arms = {}
    for ident, bundle in bundle_roots.items():
        for suffix, viewer, resident in (("bundle", args.e6, False), ("resident", args.e7, True)):
            name = f"{ident}-{suffix}"
            arms[name] = take_views(args, name, bundle, viewer, resident, frames)
    order = ("r6-bundle", "d7-bundle", "r6-resident", "d7-resident")
    rendered_at = time.monotonic()
    video, crops = encode_grid(args, frames, order)
    write_json(args.out / "comparison.json", {"status": "passed", "render_scope": "offline full-clip final maps",
        "source_indexes": index, "view_order": order, "point_budget": 48000, "resolution": [WIDTH, HEIGHT],
        "capture_wall_seconds": round(rendered_at - started, 3),
        "grid_and_encoding_wall_seconds": round(time.monotonic() - rendered_at, 3),
        "source_indices": sorted(selection), "video_sha256": video, "crops": crops,
        "arms": {name: {k: v for k, v in value.items() if k not in {"frames", "stages"}} for name, value in arms.items()}})
    print(video)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("capture", "old-spz", "old-source", "new-seed", "e6", "e7", "package", "out"):
        parser.add_argument("--" + name, required=True, type=lambda item: Path(item).resolve())
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    if args.out.is_relative_to(REPO):
        parser.error("Use a new private output directory outside the checkout")
    args.out.mkdir(parents=True)
    try:
        run(args)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Road Spark comparison failed: {error}\n")


if __name__ == "__main__":
    main()
