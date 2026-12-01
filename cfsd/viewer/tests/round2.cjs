const assert = require("node:assert/strict");
const { mkdir, writeFile } = require("node:fs/promises");
const { join } = require("node:path");
const { chromium } = require("playwright");

const out = process.env.DIY_R2_OUT;
const urls = {
  direct: process.env.DIY_R2_DIRECT,
  library: process.env.DIY_R2_LIBRARY,
  short: process.env.DIY_R2_SHORT,
  completion: process.env.DIY_R2_COMPLETION,
  video: process.env.DIY_R2_VIDEO,
  a: process.env.DIY_R2_A,
  aSensor: process.env.DIY_R2_A_SENSOR,
};

async function open(browser, url, query = "?dpr=.35") {
  const context = await browser.newContext({ viewport: { width: 1120, height: 785 }, acceptDownloads: true });
  const external = [], errors = [];
  const origin = new URL(url).origin;
  await context.route("**/*", async (route) => {
    const request = route.request(), target = new URL(request.url());
    if ((target.protocol === "http:" || target.protocol === "https:") && (target.origin !== origin || request.method() !== "GET")) {
      external.push([request.method(), request.url()]);
      await route.abort();
    } else await route.continue();
  });
  const page = await context.newPage();
  page.setDefaultTimeout(35000);
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto(url + query);
  return { context, page, external, errors };
}

const inspect = (page) => page.evaluate(() => window.diyObserver.inspect());
const stateIs = (page, fields) => page.waitForFunction((wanted) => {
  const actual = window.diyObserver?.inspect();
  return actual && Object.entries(wanted).every(([name, value]) => actual[name] === value);
}, fields);
const text = (page, id) => page.locator(`#${id}`).textContent();
const selectMode = (page, mode) => page.locator(`[data-mode="${mode}"]`).click();
const jump = (page, ...steps) => page.locator("#timeline").evaluate((slider, items) => {
  for (const i of items) {
    slider.value = i;
    slider.dispatchEvent(new Event("input", { bubbles: true }));
  }
}, steps);
const save = (page, name) => out ? page.screenshot({ path: join(out, name), fullPage: true }) : Promise.resolve();

async function withPage(browser, url, fn, query) {
  const run = await open(browser, url, query);
  try {
    await fn(run.page, run.context);
    assert.deepEqual(run.external, [], "offline browser made no external request");
    assert.deepEqual(run.errors, []);
  } catch (error) {
    console.error("failed route", url, await inspect(run.page).catch(() => null), run.errors);
    throw error;
  } finally {
    await run.context.close();
  }
}

async function testFull(browser) {
  let fixedCatalog;
  for (const kind of ["direct", "library"]) {
    if (!urls[kind]) continue;
    await withPage(browser, urls[kind], async (page, context) => {
      const response = await context.request.get(`${urls[kind]}/library.json`);
      assert.match(response.headers()["content-security-policy"], /connect-src 'self'/);
      const catalog = await response.json();
      if (fixedCatalog) assert.deepEqual(catalog, fixedCatalog);
      else fixedCatalog = catalog;
      const scene = catalog.scenes[0];
      const snapshots = scene.snapshots;
      assert.equal(snapshots.length, 6);
      assert.deepEqual(scene.coordinates.source_origin_m, [1012.5, -75, 21]);
      assert.equal(scene.coordinates.source_world_frame, "survey_demo_flu");
      assert.equal(scene.source_profile.nature, "synthetic");
      if (process.env.DIY_R2_INPUT_SHA) {
        assert.equal(scene.source_profile.container, "directory_sequence");
        assert.equal(scene.input_sha256, process.env.DIY_R2_INPUT_SHA);
      }
      await stateIs(page, { current: snapshots[0].snapshot_id, status: "ready" });

      for (const i of [0, 2, 5]) {
        await jump(page, i);
        await stateIs(page, { current: snapshots[i].snapshot_id });
        await selectMode(page, "original");
        const options = await page.locator("#original-camera option").evaluateAll((list) => list.map((item) => item.value));
        assert.deepEqual(options, i === 2 ? ["left"] : ["front", "left"]);
        if (i === 2) assert.match(await text(page, "camera-notice"), /无已确认前相机原片/);
        const photo = snapshots[i].cameras.find((item) => item.camera_id === "left");
        await page.locator("#original-camera").selectOption("left");
        await page.locator("#media-view img").waitFor({ state: "visible" });
        assert.equal(await text(page, "observed"), `${photo.captured.ns} ns · ${photo.captured.clock_domain}`);
        assert.match(await text(page, "camera-notice"), new RegExp(photo.frame_id));
        assert.equal(await text(page, "world"), "survey_demo_flu");
        assert.equal(await text(page, "age"), "未知");
        if (kind === "direct" && i === 2) await save(page, "01-missing-front.png");
      }
      if (kind !== "direct") return;

      await jump(page, 0);
      await stateIs(page, { current: snapshots[0].snapshot_id });
      await selectMode(page, "geometry");
      assert.match((await inspect(page)).renderer.renderer, /SwiftShader/);
      for (const view of ["side", "top", "free", "tesla"]) {
        await page.locator(`[data-camera="${view}"]`).click();
        assert.equal((await inspect(page)).renderer.camera, view);
      }
      await page.locator("#ai").check();
      await selectMode(page, "ai_repair");
      await page.locator(".comparison canvas").waitFor();
      assert.equal(await page.locator("#media-view").getAttribute("data-changed-pixels"), "603");
      assert.match(await text(page, "provenance"), /模拟增强（mock）/);
      await save(page, "02-verified-c-repair.png");
      await selectMode(page, "ai_completion");
      await page.locator(".comparison canvas").waitFor();
      assert.equal(await page.locator("#media-view").getAttribute("data-changed-pixels"), "0");
      await page.locator("#ai").uncheck();
      assert.match(await text(page, "provenance"), /几何重建/);
      assert.equal(await page.locator(".comparison canvas").count(), 0);

      // Visit every retained keyframe on the full 30-second capture.
      for (let i = 1; i < snapshots.length; i++) {
        await jump(page, i);
        await stateIs(page, { current: snapshots[i].snapshot_id });
      }
      await jump(page, 4, 5, 4, 5);
      await stateIs(page, { current: snapshots[5].snapshot_id });
      await page.locator("#profile").selectOption("reorder");
      await page.evaluate(() => {
        const el = document.querySelector("#timeline");
        el.value = 0;
        el.dispatchEvent(new Event("input", { bubbles: true }));
        document.querySelector("#online").click();
      });
      await stateIs(page, { current: snapshots[5].snapshot_id, status: "offline" });
      await save(page, "03-offline-retains.png");
      await page.evaluate(() => {
        document.querySelector("#online").click();
        const el = document.querySelector("#timeline");
        for (const i of [3, 1, 2]) {
          el.value = i;
          el.dispatchEvent(new Event("input", { bubbles: true }));
        }
      });
      await stateIs(page, { current: snapshots[2].snapshot_id, status: "ready" });
      await page.waitForFunction(() => window.diyObserver.inspect().discarded >= 2);
      assert.equal((await inspect(page)).current, snapshots[2].snapshot_id);
      await selectMode(page, "original");
      await page.locator("#original-camera").selectOption("left");
      await page.locator("#draft").click();
      const draft = JSON.parse(await text(page, "draft-json"));
      assert.equal(draft.camera_id, "left");
      assert.equal(draft.camera_frame_id, "left-0125");
      assert.equal(draft.source_world_frame, "survey_demo_flu");
      assert.equal(draft.snapshot_id, snapshots[2].snapshot_id);
      assert.equal(Date.parse(draft.expires_at) - Date.parse(draft.created_at), 30000);
      const [download] = await Promise.all([page.waitForEvent("download"), page.locator("#export-session").click()]);
      assert.equal(download.suggestedFilename(), "diy-observation-session.json");
      if (out) await download.saveAs(join(out, "session.json"));
      const session = await page.evaluate(() => window.diyObserver.session());
      assert.equal(session.data_age_ms, null);
      if (process.env.DIY_R2_INPUT_SHA) assert.equal(session.input_sha256, process.env.DIY_R2_INPUT_SHA);
      assert.ok(session.caches.renderers <= session.caches.limits.renderers);
      assert.ok(session.caches.media <= session.caches.limits.media);
      assert.ok(session.caches.snapshots <= session.caches.limits.snapshots);
      const samples = session.events.filter((item) => item.event === "snapshot");
      assert.ok(samples.some((item) => item.cache === "uncached" && item.renderer_ready_ms > 0));
      assert.ok(samples.some((item) => item.cache === "snapshot" && item.link_wait_ms === 0));
      console.log("FULL", JSON.stringify({ records: snapshots.length, lastT: snapshots.at(-1).t,
        compared: [0, 2, 5], cached: session.caches, counts: session.counts,
        failures: samples.filter((item) => ["timeout", "failed", "loss"].includes(item.outcome)).length,
        stale: samples.filter((item) => item.outcome === "stale").length }));
    });
  }
}

async function testShort(browser) {
  if (!urls.short) return;
  await withPage(browser, urls.short, async (page, context) => {
    const catalog = (await (await context.request.get(`${urls.short}/library.json`)).json()).scenes[0];
    const i = catalog.snapshots.findIndex((s) => s.cameras.length === 1 && s.cameras[0].camera_id === "left");
    assert.ok(i >= 0);
    await stateIs(page, { status: "ready" });
    await jump(page, i);
    await stateIs(page, { current: catalog.snapshots[i].snapshot_id });
    await selectMode(page, "original");
    await page.locator("#media-view img").waitFor();
    assert.equal(await page.locator("#original-camera").inputValue(), "left");
    console.log("SHORT GAP", JSON.stringify({ index: i, camera: "left", snapshot: catalog.snapshots[i].snapshot_id }));
  });
}

async function testCompletion(browser) {
  if (!urls.completion) return;
  await withPage(browser, urls.completion, async (page) => {
    await stateIs(page, { status: "ready" });
    await page.locator("#ai").check();
    await selectMode(page, "ai_completion");
    await page.locator(".comparison canvas").waitFor();
    assert.match(await text(page, "provenance"), /AI 补全.*mock/);
    assert.equal(await page.locator("#media-view").getAttribute("data-changed-pixels"), "290");
    assert.match(await text(page, "mask-status"), /白色为该类改动/);
    await save(page, "04-verified-c-completion.png");
    console.log("C STARTER COMPLETION", JSON.stringify({ pixels: 290, renderer: (await inspect(page)).renderer.staticSplats }));
  });
}

async function testVideo(browser) {
  if (!urls.video) return;
  await withPage(browser, urls.video, async (page) => {
    await stateIs(page, { status: "ready" });
    await selectMode(page, "projection");
    const video = page.locator("#media-view video");
    await video.waitFor();
    const getMask = async (index) => {
      await page.waitForFunction((i) => document.querySelector("#mask-sample")?.dataset.maskFrame === String(i)
        && !!document.querySelector("#mask-sample img"), index);
      return page.locator("#mask-sample img").evaluate((image) => {
        const canvas = document.createElement("canvas"), ctx = canvas.getContext("2d");
        ctx.drawImage(image, 0, 0);
        return ctx.getImageData(0, 0, 1, 1).data[0];
      });
    };
    assert.equal(await getMask(0), 255);
    await video.evaluate((element) => { element.currentTime = .55; });
    assert.equal(await getMask(2), 255);
    await video.evaluate((element) => { element.currentTime = .26; });
    assert.equal(await getMask(1), 0);
    await save(page, "05-b-mask-pts.png");
    console.log("B MASK PTS", JSON.stringify({ indices: [0, 2, 1], pixels: [255, 255, 0] }));
  });
}

async function testA(browser) {
  if (!urls.a) return;
  await withPage(browser, urls.a, async (page) => {
    if (await page.locator("#play").count() && await page.locator("#current").count()) {
      await stateIs(page, { status: "ready" });
      assert.equal((await inspect(page)).sourceProfile.nature, "synthetic");
      console.log("A REPLAY ENTRY", JSON.stringify((await inspect(page)).current));
    } else {
      await page.waitForFunction(() => window.__fsd?.ready);
      const info = await page.evaluate(() => ({ ready: __fsd.ready, splats: __fsd.nStatic, errors: __fsd.errors }));
      assert.equal(info.ready, true);
      assert.ok(info.splats > 0);
      assert.deepEqual(info.errors, []);
      console.log("A OFFLINE ORIGINAL PACKAGE", JSON.stringify(info));
    }
  }, "");
}

async function testASensor(browser) {
  if (!urls.aSensor) return;
  await withPage(browser, urls.aSensor, async (page, context) => {
    const catalog = (await (await context.request.get(`${urls.aSensor}/library.json`)).json()).scenes[0];
    assert.equal(catalog.snapshots.length, 6);
    for (const i of [0, 2, 3, 5]) {
      const snapshot = catalog.snapshots[i];
      await jump(page, i);
      await stateIs(page, { current: snapshot.snapshot_id });
      await selectMode(page, "original");
      const options = await page.locator("#original-camera option").evaluateAll((items) => items.map((item) => item.value));
      assert.deepEqual(options, i === 2 ? ["left"] : ["front", "left"]);
      await page.locator("#original-camera").selectOption("left");
      await page.locator("#media-view img").waitFor();
      const frame = snapshot.cameras.find((item) => item.camera_id === "left");
      assert.equal(await text(page, "observed"), `${frame.captured.ns} ns · ${frame.captured.clock_domain}`);
    }
    await save(page, "06-a-sensor-replay.png");
    console.log("A SENSOR WRAPPER", JSON.stringify({ inspected: [0, 2, 3, 5],
      final: (await inspect(page)).current, clock: catalog.snapshots[5].observed.clock_domain }));
  });
}

async function main() {
  assert.ok(Object.values(urls).some(Boolean), "Set at least one DIY_R2_* replay URL");
  if (out) await mkdir(out, { recursive: true });
  const browser = await chromium.launch({
    executablePath: process.env.DIY_CHROMIUM || "/usr/bin/chromium", headless: true,
    args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
      "--disable-accelerated-video-decode"],
  });
  try {
    await testFull(browser);
    await testShort(browser);
    await testCompletion(browser);
    await testVideo(browser);
    await testA(browser);
    await testASensor(browser);
    if (out) await writeFile(join(out, "checks.txt"), "Completed all explicitly configured entry points.\n");
  } finally { await browser.close(); }
}
main().catch((error) => { console.error(error); process.exitCode = 1; });
