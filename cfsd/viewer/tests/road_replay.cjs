const assert = require("node:assert/strict");
const { readFile, writeFile } = require("node:fs/promises");
const { join } = require("node:path");
const { chromium } = require("playwright");

const origin = new URL(process.env.DIY_ROAD_URL);
const out = process.env.DIY_ROAD_OUT;
const pixelRatio = process.env.DIY_ROAD_DPR || ".25";
const input = process.env.DIY_ROAD_CAPTURE;
const anchor = process.env.DIY_ROAD_ANCHOR || "vehicle";
const current = (page) => page.evaluate(() => window.diySyncReplay.inspect().current);
const events = (page) => page.evaluate(() => window.diySyncReplay.events());

async function event(page, type, fields = {}, offset = 0) {
  const handle = await page.waitForFunction(({ type, fields, offset }) =>
    window.diySyncReplay?.events().slice(offset).find((entry) => entry.type === type &&
      Object.entries(fields).every(([name, value]) => entry[name] === value)), { type, fields, offset });
  try {
    return await handle.jsonValue();
  } finally {
    await handle.dispose();
  }
}

async function seek(page, index) {
  await page.locator("#timeline").evaluate((slider, desired) => {
    slider.value = String(desired);
    slider.dispatchEvent(new Event("input", { bubbles: true }));
  }, index);
}

function assertPaint(entry) {
  assert.equal(entry.rendered_snapshot_id, entry.geometry_id);
  assert.equal(entry.anchor, anchor);
  if (process.env.DIY_RENDERER) assert.equal(entry.render_path, process.env.DIY_RENDERER);
  assert(entry.changed_pixels > 0);
  assert.match(entry.renderer, /SwiftShader/);
}

async function main() {
  const browser = await chromium.launch({ executablePath: process.env.DIY_CHROMIUM || "/usr/bin/chromium",
    headless: true, args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });
  const context = await browser.newContext({ viewport: { width: 1120, height: 785 } });
  const page = await context.newPage();
  page.setDefaultTimeout(120000);
  const errors = [], external = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await context.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (["http:", "https:"].includes(url.protocol) && url.origin !== origin.origin) {
      external.push(url.href);
      return route.abort();
    }
    return route.continue();
  });
  try {
    const query = new URLSearchParams({ live: "1", quiet: "1", anchor, dpr: pixelRatio });
    if (process.env.DIY_RENDERER) query.set("renderer", process.env.DIY_RENDERER);
    await page.goto(new URL(`/sync?${query}`, origin).href);
    const publication = await page.evaluate(async () =>
      (await (await fetch("/live.json")).json()));
    const { scene, final_snapshot_id: finalId } = publication;
    const replay = scene.sensor_replay;
    const camera = replay.primary_camera_id;
    const ids = Object.keys(replay.originals);
    let size = [1226, 370];
    assert(scene.snapshots.length >= 3);
    assert(replay.ticks.length >= ids.length);
    if (input) {
      const read = async (path) => JSON.parse(await readFile(join(input, path), "utf8"));
      const capture = await read("observed/capture.json");
      const observed = capture.frames;
      const holdout = (await read("evaluation/reference.json")).frames;
      assert.equal(scene.scene_id, capture.scene_id);
      assert(holdout.length > 0);
      assert.deepEqual(ids.sort(), observed.map((frame) => frame.frame_id).sort());
      for (const frame of observed) {
        assert.equal(replay.originals[frame.frame_id].captured_at_ns, frame.timestamp_ns);
      }
      assert(holdout.every((frame) => !ids.includes(frame.frame_id)));
      size = [observed[0].image_width, observed[0].image_height];
    } else {
      assert.equal(scene.scene_id, "kitti-odometry-04");
      assert.equal(ids.length, 41);
      assert(ids.every((id) => Number(id.split("-").at(-1)) % 5 !== 4));
    }

    const firstTick = replay.ticks.find((tick) => tick.geometry_id === scene.snapshots[0].snapshot_id);
    const lastTick = replay.ticks.at(-1);
    const first = await event(page, "geometry_first_paint", { frame_id: firstTick.originals[camera] });
    const last = await event(page, "view_drawn", { geometry_id: finalId, frame_id: lastTick.originals[camera] });
    assertPaint(first);
    assertPaint(last);
    console.log(JSON.stringify({ first_paint_ms: first.elapsed_ms, final_paint_ms: last.elapsed_ms }));

    await page.locator("#live-mode").click();
    const middle = scene.snapshots[Math.floor(scene.snapshots.length / 2)];
    const index = replay.ticks.findIndex((tick) => tick.geometry_id === middle.snapshot_id);
    const middleFrame = replay.ticks[index].originals[camera];
    let transientFailure = null;
    if (process.env.DIY_ROAD_FAULT === "1") {
      const url = new URL(replay.originals[middleFrame].media.url, origin).href;
      const held = await current(page);
      await context.route(url, (route) => route.abort());
      await seek(page, index);
      transientFailure = await event(page, "asset_error", { geometry_id: middle.snapshot_id, frame_id: middleFrame });
      assert.deepEqual(await current(page), held);
      assert.equal(await page.locator("#timeline").inputValue(), String(held.index));
      await context.unroute(url);
    }
    let stress = null;
    if (process.env.DIY_ROAD_STRESS === "1") {
      const held = await current(page);
      const prior = scene.snapshots[1], target = scene.snapshots[2];
      const targetIndex = (snap) => replay.ticks.findIndex((t) => t.geometry_id === snap.snapshot_id);
      const spz = (snap) => new URL("/bundles/" + snap.bundle + "/static.spz", origin).href;
      const old = { ...publication, cutoff_ns: prior.cutoff.ns, sequence: 8, revision: publication.revision + 1 };
      await context.route("**/live.json", (route) => route.fulfill({ json: old }), { times: 1 });
      await event(page, "stale_publication", { cutoff_ns: prior.cutoff.ns });
      assert.deepEqual(await current(page), held);
      assert.equal(await page.evaluate(() => window.diySyncReplay.liveStatus().latest_cutoff_ns), lastTick.cutoff_ns);

      await context.route(spz(prior), (route) => route.fulfill({ status: 503, body: "test unavailable" }), { times: 1 });
      await seek(page, targetIndex(prior));
      const failed = await event(page, "asset_error", { geometry_id: prior.snapshot_id });
      assert.deepEqual(await current(page), held);

      let unblock;
      const gate = new Promise((resolve) => { unblock = resolve; });
      const delayed = page.waitForRequest(spz(prior));
      await context.route(spz(prior), async (route) => {
        await gate;
        await route.continue().catch(() => {});
      }, { times: 1 });
      await seek(page, targetIndex(prior));
      await delayed;
      const offset = (await events(page)).length;
      const jumps = Array.from({ length: 32 }, (_, i) => i % 2 ? targetIndex(target) : index);
      await page.locator("#timeline").evaluate((slider, jumps) => {
        for (const index of jumps) {
          slider.value = index;
          slider.dispatchEvent(new Event("input", { bubbles: true }));
        }
      }, jumps);
      unblock();
      const accepted = await event(page, "view_drawn", { geometry_id: target.snapshot_id }, offset);
      assertPaint(accepted);
      const committed = (await events(page)).slice(offset).filter((e) => e.type === "selection_committed");
      assert.deepEqual(committed.map((e) => e.geometry_id), [target.snapshot_id]);
      assert.equal(await page.locator("#geometry iframe").count(), 1);
      for (const key of ["eye", "target"]) {
        assert(Math.hypot(...accepted.local_pose[key].map((v, i) => v - last.local_pose[key][i])) < 1e-5);
      }
      const cache = await page.evaluate(() => document.querySelector("#geometry iframe.active").contentWindow.diyObserverBridge.info());
      assert(cache.resident_meshes <= 2 && cache.disposed_meshes >= 1 && cache.waiting_stages === 0);
      stress = { jumps: jumps.length, after_503: failed.error, committed, accepted, cache };
    }
    const beforeSeek = (await events(page)).length;
    await seek(page, index);
    const historical = await event(page, "view_drawn", { geometry_id: middle.snapshot_id, view: "follow",
      frame_id: middleFrame }, beforeSeek);
    assertPaint(historical);

    const beforeSwitch = (await events(page)).length;
    await page.locator("[data-view=side]").click();
    const side = await event(page, "view_switch_drawn", { geometry_id: middle.snapshot_id, view: "side" }, beforeSwitch);
    assertPaint(side);
    assert.equal(side.frame_id, historical.frame_id);
    const held = await current(page);
    const beforeOffline = (await events(page)).length;
    await context.setOffline(true);
    await event(page, "transport_disconnected", {}, beforeOffline);
    assert.deepEqual(await current(page), held);
    await context.setOffline(false);
    await event(page, "transport_reconnected", {}, beforeOffline);
    assert.deepEqual(await current(page), held);

    const beforeFollow = (await events(page)).length;
    await page.locator("[data-view=follow]").click();
    assertPaint(await event(page, "view_switch_drawn", { geometry_id: middle.snapshot_id, view: "follow" }, beforeFollow));
    const afterReconnect = (await events(page)).length;
    await page.locator("#live-mode").click();
    const resumed = await event(page, "view_drawn", { geometry_id: finalId, frame_id: last.frame_id }, afterReconnect);
    assertPaint(resumed);

    const decoded = await page.evaluate(async ({ originals, size }) => {
      const photos = Object.values(originals);
      let count = 0;
      for (let i = 0; i < photos.length; i += 4) {
        await Promise.all(photos.slice(i, i + 4).map(async (photo) => {
          const image = new Image();
          image.src = photo.media.url;
          await image.decode();
          if (image.naturalWidth === size[0] && image.naturalHeight === size[1]) count++;
        }));
      }
      return count;
    }, { originals: replay.originals, size });
    assert.equal(decoded, ids.length);
    let fallback = null;
    if (stress) {
      const differentCar = scene.snapshots[1];
      const url = new URL("/bundles/" + differentCar.bundle + "/timeline.json", origin);
      await context.route(url.href, async (route) => {
        const timeline = await (await route.fetch()).json();
        timeline.car.length += .1;
        await route.fulfill({ json: timeline });
      });
      await page.locator("#live-mode").click();
      const offset = (await events(page)).length;
      await seek(page, replay.ticks.findIndex((t) => t.geometry_id === differentCar.snapshot_id));
      await event(page, "renderer_fallback", { geometry_id: differentCar.snapshot_id }, offset);
      fallback = await event(page, "view_drawn", { geometry_id: differentCar.snapshot_id, render_path: "bundle" }, offset);
      assert(fallback.changed_pixels > 0 && fallback.rendered_snapshot_id === differentCar.snapshot_id);
      assert.equal(await page.locator("#geometry iframe").count(), 1);
    }
    assert.deepEqual(errors, []);
    assert.deepEqual(external, []);
    const result = { scene_id: scene.scene_id, snapshots: scene.snapshots.length, originals_decoded: decoded,
      holdout_exposures_in_catalog: 0, first, historical, side, last, held, resumed, transientFailure, stress, fallback,
      events: await events(page), errors, external };
    if (out) await writeFile(out, JSON.stringify(result, null, 2) + "\n");
    console.log(JSON.stringify({ scene_id: result.scene_id, snapshots: result.snapshots, decoded,
      first: first.frame_id, middle: historical.frame_id, last: last.frame_id,
      side_ms: side.elapsed_ms - side.view_input_elapsed_ms }));
  } catch (error) {
    if (out) await writeFile(out + ".failed", JSON.stringify({ error: error.message, errors, external,
      events: await events(page).catch(() => []) }, null, 2));
    throw error;
  } finally {
    await browser.close();
  }
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
