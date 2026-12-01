const assert = require("node:assert/strict");
const { mkdir, writeFile } = require("node:fs/promises");
const { join } = require("node:path");
const { chromium } = require("playwright");

const urls = {
  full: process.env.DIY_R3_FULL,
  first: process.env.DIY_R3_FIRST,
  joined: process.env.DIY_R3_JOINED,
  clean: process.env.DIY_R3_CLEAN,
  stream: process.env.DIY_R3_STREAM,
  bFirst: process.env.DIY_R3_B_FIRST,
};
const out = process.env.DIY_R3_OUT;
const inputHash = "1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad";
const bPrefixHash = "3848891c011f604f9f99dc63e0d3e4d5634dddfef9e63c540456551bcc40ec7a";

const inspect = (page) => page.evaluate(() => window.diySyncReplay.inspect());
const events = (page) => page.evaluate(() => window.diySyncReplay.events());
const waitForEvent = (page, name) => page.waitForFunction((type) =>
  window.diySyncReplay?.events().some((event) => event.type === type), name);
const at = (page, fields) => page.waitForFunction((wanted) => {
  const current = window.diySyncReplay?.inspect().current;
  return current && Object.entries(wanted).every(([key, value]) => current[key] === value);
}, fields);
const now = (page, id) => page.locator(`#${id}`).textContent();
const seek = (page, index) => page.locator("#timeline").evaluate((input, value) => {
  input.value = value;
  input.dispatchEvent(new Event("input", { bubbles: true }));
}, index);
const screenshot = async (page, name) => {
  if (out) await page.screenshot({ path: join(out, name) });
};

async function open(browser, url, fn, expectedHash) {
  const context = await browser.newContext({ viewport: { width: 1120, height: 785 } });
  const external = [], errors = [], blocked = [];
  await context.route("**/*", async (route) => {
    const request = route.request();
    const target = new URL(request.url());
    if (["http:", "https:"].includes(target.protocol) &&
        (target.origin !== new URL(url).origin || request.method() !== "GET")) {
      external.push([request.method(), request.url()]);
      await route.abort();
      return;
    }
    if (blocked.includes(target.pathname)) await route.abort();
    else await route.continue();
  });
  const page = await context.newPage();
  page.on("pageerror", (error) => errors.push(error.message));
  page.setDefaultTimeout(45000);
  try {
    await page.goto(`${url}/sync?dpr=.35`);
    await waitForEvent(page, "geometry_first_paint");
    const catalog = await context.request.get(`${url}/library.json`);
    assert.match(catalog.headers()["content-security-policy"], /connect-src 'self'/);
    const { scenes: [scene] } = await catalog.json();
    assert.equal(scene.sensor_replay.input_sha256, expectedHash);
    assert.equal(scene.sensor_replay.source.nature, "synthetic");
    validateJoin(scene);
    const details = await fn(page, context, scene, blocked);
    assert.deepEqual(external, []);
    assert.deepEqual(errors, []);
    return { ...details, external_requests: external.length, page_errors: errors, events: await events(page) };
  } catch (error) {
    console.error("failed route", url, await inspect(page).catch(() => null), errors);
    const trace = await events(page).catch(() => []);
    if (out) await writeFile(join(out, "failed-events.json"), JSON.stringify(trace, null, 2) + "\n");
    console.error("unproven geometry or asset errors", trace.filter(({ type }) =>
      ["geometry_unproven", "asset_error", "replay_error"].includes(type)));
    console.error("recent events", trace.slice(-3));
    throw error;
  } finally {
    await context.close();
  }
}

function validateJoin({ sensor_replay: replay, snapshots }) {
  let seenCutoff = -1n;
  const originalsSeen = new Set();
  const byCutoff = [...snapshots].sort((a, b) => BigInt(a.cutoff.ns) < BigInt(b.cutoff.ns) ? -1 : 1);
  for (const tick of replay.ticks) {
    const cutoff = BigInt(tick.cutoff_ns);
    assert(cutoff > seenCutoff);
    seenCutoff = cutoff;
    const expected = byCutoff.findLast((geometry) => BigInt(geometry.cutoff.ns) <= cutoff);
    assert.equal(tick.geometry_id, expected?.snapshot_id ?? null);
    for (const [camera, frameId] of Object.entries(tick.originals)) {
      const photo = replay.originals[frameId];
      assert.equal(photo.camera_id, camera);
      assert(BigInt(photo.captured_at_ns) <= cutoff);
      originalsSeen.add(frameId);
    }
  }
  assert.equal(originalsSeen.size, Object.keys(replay.originals).length);
}

async function digestVisibleOriginal(page) {
  return page.locator("#original img").evaluate(async (image) => {
    const canvas = document.createElement("canvas");
    canvas.width = image.naturalWidth;
    canvas.height = image.naturalHeight;
    const ctx = canvas.getContext("2d");
    ctx.drawImage(image, 0, 0);
    const data = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
    const hash = await crypto.subtle.digest("SHA-256", data);
    const sha256 = Array.from(new Uint8Array(hash), (byte) => byte.toString(16).padStart(2, "0")).join("");
    return { sha256, width: canvas.width, height: canvas.height };
  });
}

async function full(page, context, { sensor_replay: replay, snapshots }, blocked) {
  assert.equal(replay.ticks.length, 300);
  assert.equal(Object.keys(replay.originals).length, 593);
  assert.equal(snapshots.length, 6);
  assert.equal(replay.clock_mapping, null);
  await at(page, { index: 0, frame_id: "front-0000", view: "follow", geometry_age_ns: "0",
    captured_at_ns: "1799999999000000123", cutoff_ns: "1799999999007000123" });
  assert.equal(await now(page, "domain"), "diy_b_synthetic_sensor_ns");
  const first = (await events(page)).find((event) => event.type === "geometry_first_paint");
  assert(first.changed_pixels > 0);
  assert(first.elapsed_ms >= first.selected_elapsed_ms);
  await screenshot(page, "01-follow.png");

  await page.locator("[data-view=side]").click();
  await waitForEvent(page, "view_switch_drawn");
  await at(page, { frame_id: "front-0000", view: "side" });
  assert.match(await now(page, "view"), /侧视 · 生成视角/);
  await screenshot(page, "02-side.png");

  await page.locator("#play").click();
  await at(page, { index: 3 });
  await page.locator("#play").click();
  const paused = await inspect(page);
  assert.equal(paused.playing, false);
  await page.waitForTimeout(425);
  assert.deepEqual(await inspect(page), paused);

  await seek(page, 125);
  await at(page, { index: 125, sensor_id: "front", frame_id: null, original_decoded: false,
    geometry_id: snapshots[2].snapshot_id });
  assert.match(await now(page, "original-message"), /缺少该传感器原片/);
  await screenshot(page, "03-missing-front.png");
  await page.locator("#camera").selectOption("left");
  await at(page, { index: 125, frame_id: "left-0125", original_decoded: true });
  await seek(page, 126);
  await at(page, { index: 126, frame_id: "left-0126", geometry_id: snapshots[2].snapshot_id,
    geometry_age_ns: "100000000" });
  assert.equal(await now(page, "geometry-cutoff"), "1800000011507000123 ns");

  const before = await inspect(page);
  const photoBefore = await digestVisibleOriginal(page);
  await page.locator("#connection").click();
  await context.setOffline(true);
  await page.waitForTimeout(325);
  const after = await inspect(page);
  assert.equal(after.connected, false);
  assert.deepEqual(after.current, before.current);
  assert.deepEqual(await digestVisibleOriginal(page), photoBefore);
  assert(await page.locator("#timeline").isDisabled());
  assert(await page.locator("#camera").isDisabled());
  await screenshot(page, "04-offline-retains.png");
  await context.setOffline(false);
  await page.locator("#connection").click();
  assert.equal((await inspect(page)).connected, true);

  await page.locator("#camera").selectOption("front");
  await seek(page, 3000);
  await at(page, { index: 299, frame_id: "front-0299", geometry_id: snapshots.at(-1).snapshot_id });
  await page.locator("#play").click();
  await at(page, { index: 0, frame_id: "front-0000" });
  await page.locator("#play").click();

  // A failed original decode must prevent complete-sequence readiness.
  const missing = replay.originals["left-0144"];
  blocked.push(missing.media.url);
  const incomplete = await page.evaluate(() => window.diySyncReplay.verifySequence());
  assert.equal(incomplete.ready, false);
  assert.equal(incomplete.geometries_drawn, 6);
  assert(incomplete.failures.includes(missing.frame_id));
  assert(!(await events(page)).some((event) => event.type === "sequence_interaction_ready"));
  blocked.pop();
  const result = await page.evaluate(() => window.diySyncReplay.verifySequence());
  assert.deepEqual(result, { ready: true, originals_decoded: 593, geometries_drawn: 6, failures: [] });
  await waitForEvent(page, "sequence_interaction_ready");
  return { ...result, controlled_decode_failure: incomplete, offline_original: { ...before.current, ...photoBefore } };
}

async function first(page, _context, { sensor_replay: replay, snapshots }) {
  assert.equal(replay.cameras.length, 1);
  assert.equal(Object.keys(replay.originals).length, 1);
  assert.equal(snapshots.length, 1);
  assert.deepEqual(replay.ticks[0].originals, { front: "front-0000" });
  await at(page, { geometry_age_ns: "0", frame_id: "front-0000", original_decoded: true });
  const result = await page.evaluate(() => window.diySyncReplay.verifySequence());
  assert.deepEqual(result, { ready: true, originals_decoded: 1, geometries_drawn: 1, failures: [] });
  const before = (await events(page)).length;
  await page.locator("[data-view=side]").click();
  await at(page, { view: "side", frame_id: "front-0000" });
  await page.waitForFunction((offset) => window.diySyncReplay.events().slice(offset).some((event) =>
    event.type === "view_switch_drawn" && event.view === "side"), before);
  assert.match(await now(page, "view"), /侧视 · 生成视角/);
  await screenshot(page, "05-D-round3-front-only.png");
  return result;
}

async function joined(page, _context, { sensor_replay: replay }) {
  assert.equal(replay.ticks.length, 301);
  assert.equal(Object.keys(replay.originals).length, 593);
  assert.equal(replay.ticks[0].cutoff_ns, "1799999999000000123");
  assert.deepEqual(replay.ticks[0].originals, { front: "front-0000" });
  assert.equal(replay.ticks[1].cutoff_ns, "1799999999007000123");
  await at(page, { index: 0, frame_id: "front-0000", cutoff_ns: "1799999999000000123" });
  await page.locator("#camera").selectOption("left");
  await at(page, { index: 0, sensor_id: "left", frame_id: null });
  await seek(page, 1);
  await at(page, { index: 1, sensor_id: "left", frame_id: "left-0000", geometry_age_ns: "7000000" });
  return { ticks: replay.ticks.length, first: replay.ticks[0], grouped: replay.ticks[1] };
}

async function verifyAll(page, replay, geometries, ticks, originals = 593) {
  assert.equal(replay.ticks.length, ticks);
  assert.equal(Object.keys(replay.originals).length, originals);
  await at(page, { index: 0, frame_id: "front-0000", geometry_age_ns: "0" });
  const begin = await page.evaluate(() => performance.now());
  const result = await page.evaluate(() => window.diySyncReplay.verifySequence());
  assert.deepEqual(result, { ready: true, originals_decoded: originals, geometries_drawn: geometries, failures: [] });
  return { ...result, verification_started_ms: begin };
}

const clean = (page, _context, { sensor_replay: replay }) => verifyAll(page, replay, 6, 300);
async function stream(page, _context, { sensor_replay: replay }) {
  const result = await verifyAll(page, replay, 7, 307);
  assert.equal(replay.ticks[0].cutoff_ns, "1799999999000000123");
  assert.deepEqual(replay.ticks[0].originals, { front: "front-0000" });
  assert.equal(replay.ticks[1].cutoff_ns, "1799999999007000123");
  return result;
}

async function bFirst(page, _context, { sensor_replay: replay }) {
  assert.deepEqual(replay.cameras.map(({ camera_id }) => camera_id), ["front"]);
  assert.equal(replay.ticks.at(-1).originals.front, "front-0049");
  return verifyAll(page, replay, 1, 50, 50);
}

async function main() {
  assert(Object.values(urls).some(Boolean), "set a DIY_R3_* replay URL");
  if (out) await mkdir(out, { recursive: true });
  const browser = await chromium.launch({
    executablePath: process.env.DIY_CHROMIUM || "/usr/bin/chromium", headless: true,
    args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
      "--disable-accelerated-video-decode"],
  });
  try {
    for (const [mode, test] of Object.entries({ full, first, joined, clean, stream, bFirst })) {
      if (!urls[mode]) continue;
      const result = await open(browser, urls[mode], test, mode === "bFirst" ? bPrefixHash : inputHash);
      if (out) await writeFile(join(out, `${mode}.json`), JSON.stringify(result, null, 2) + "\n");
      const timings = result.events.filter(({ type }) =>
        ["geometry_first_paint", "view_switch_drawn", "sequence_interaction_ready"].includes(type));
      console.log(JSON.stringify({ mode, ...result, events: timings }));
    }
  } finally {
    await browser.close();
  }
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
