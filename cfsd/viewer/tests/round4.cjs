const assert = require("node:assert/strict");
const { mkdir, lstat, readFile, rename, symlink, writeFile } = require("node:fs/promises");
const { join } = require("node:path");
const { chromium } = require("playwright");

const origin = new URL(process.env.DIY_R4_URL);
const root = process.env.DIY_R4_ROOT;
const out = process.env.DIY_R4_OUT;
const steps = process.env.DIY_R4_STEPS?.split(",").map(Number) ?? [];
const scenario = process.env.DIY_R4_CASE ?? "stream";
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const current = (page) => page.evaluate(() => window.diySyncReplay.inspect().current);
const state = (page) => page.evaluate(() => window.diySyncReplay.liveStatus());
const events = (page) => page.evaluate(() => window.diySyncReplay.events());
const selectView = (page, name) => page.locator(`[data-view=${name}]`).click();

async function event(page, type, fields = {}, offset = 0) {
  const value = await page.waitForFunction(({ type, fields, offset }) =>
    window.diySyncReplay?.events().slice(offset).find((item) => item.type === type &&
      Object.entries(fields).every(([key, val]) => item[key] === val)), { type, fields, offset });
  const entry = await value.jsonValue();
  await value.dispose();
  return entry;
}

async function chosen(page, fields) {
  await page.waitForFunction((fields) => {
    const actual = window.diySyncReplay?.inspect().current;
    return actual && Object.entries(fields).every(([key, val]) => actual[key] === val);
  }, fields);
  return current(page);
}

async function advance(seq) {
  const dir = `versions/${String(seq).padStart(5, "0")}`;
  const notice = JSON.parse(await readFile(join(root, dir, "event.json"), "utf8"));
  const staging = join(root, `.test-latest-${process.pid}`);
  await symlink(dir, staging);
  await rename(staging, join(root, "latest"));
  return notice;
}

function pixelProof(e) {
  assert(e.changed_pixels > 0);
  assert.equal(e.geometry_id, e.rendered_snapshot_id);
  assert.match(e.renderer, /SwiftShader/);
  assert(e.elapsed_ms >= e.received_elapsed_ms);
}

async function photoHash(page) {
  return page.locator("#original img").evaluate(async (image) => {
    const canvas = document.createElement("canvas");
    canvas.width = image.naturalWidth;
    canvas.height = image.naturalHeight;
    const context = canvas.getContext("2d");
    context.drawImage(image, 0, 0);
    const rgba = context.getImageData(0, 0, canvas.width, canvas.height).data;
    const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", rgba));
    return Array.from(hash, (byte) => byte.toString(16).padStart(2, "0")).join("");
  });
}

async function screenshot(page, name) {
  if (out) await page.screenshot({ path: join(out, name + ".png") });
}

async function switchView(page, view, geometryId) {
  const offset = (await events(page)).length;
  await selectView(page, view);
  const proof = await event(page, "view_switch_drawn", { view, geometry_id: geometryId }, offset);
  pixelProof(proof);
  return proof;
}

async function stream(page, context) {
  assert(steps.length >= 2 && root, "set DIY_R4_ROOT and DIY_R4_STEPS");
  await assert.rejects(lstat(join(root, "latest")), { code: "ENOENT" });
  await page.getByText("等待 D 发布首块").waitFor();
  assert.equal(await page.locator("iframe").count(), 0);
  const sampled = [];
  const first = await advance(steps[0]);
  const proof = await event(page, "geometry_first_paint", { geometry_id: first.snapshot.snapshot_id });
  pixelProof(proof);
  sampled.push(proof);
  await screenshot(page, "first");
  if (scenario === "indoor") {
    assert.equal(proof.anchor, "camera");
    assert.match(await page.locator("#source").textContent(), /相机坐标标记.*演示时钟/);
  }
  const next = await advance(steps[1]);
  const second = await event(page, "view_drawn", { geometry_id: next.snapshot.snapshot_id });
  pixelProof(second);
  sampled.push(second);
  for (const key of ["eye", "target"]) {
    assert(second.local_pose[key].every((x, i) => Math.abs(x - proof.local_pose[key][i]) < 1e-3),
      "incremental update should retain the local camera pose");
  }
  const side = await switchView(page, "side", next.snapshot.snapshot_id);
  assert.notDeepEqual(side.eye, second.eye);
  const top = await switchView(page, "bev", next.snapshot.snapshot_id);
  assert.notDeepEqual(top.eye, side.eye);
  assert(!(await events(page)).some(({ type }) => type === "sequence_interaction_ready"),
    "a view switch on a partial publication must not mark the whole sequence ready");

  if (scenario === "stream") {
    await page.locator("#live-mode").click();
    const held = await current(page);
    const hash = await photoHash(page);
    const historical = await advance(steps[2]);
    await event(page, "snapshot_received", { geometry_id: historical.snapshot.snapshot_id });
    assert.deepEqual(await current(page), held);
    assert.equal(await photoHash(page), hash);
    await screenshot(page, "history");
    await advance(steps[0]);
    await event(page, "update_discarded");
    assert.deepEqual(await current(page), held);
    await advance(steps[2]);
    await context.setOffline(true);
    await event(page, "transport_disconnected");
    const missingFront = await advance(steps[3]);
    assert.deepEqual(await current(page), held);
    assert.equal(await photoHash(page), hash);
    await screenshot(page, "offline");
    await context.setOffline(false);
    await event(page, "transport_reconnected");
    assert.deepEqual(await current(page), held);
    await page.locator("#live-mode").click();
    await chosen(page, { cutoff_ns: missingFront.cutoff_ns, sensor_id: "front", frame_id: null });
    assert.match(await page.locator("#original-message").textContent(), /缺少该传感器原片/);
    await page.locator("#camera").selectOption("left");
    await chosen(page, { frame_id: "left-0125", original_decoded: true });
    await screenshot(page, "missing-front");

    const middle = await advance(steps[4]);
    await chosen(page, { cutoff_ns: middle.cutoff_ns, frame_id: "left-0136" });
    const middlePaint = await event(page, "view_drawn", { geometry_id: middle.snapshot.snapshot_id });
    pixelProof(middlePaint);
    sampled.push(middlePaint);
    const missingSide = await advance(steps[5]);
    await chosen(page, { cutoff_ns: missingSide.cutoff_ns, sensor_id: "left", frame_id: null });
    await screenshot(page, "missing-side");
    await page.locator("#camera").selectOption("front");
    await chosen(page, { frame_id: "front-0137", original_decoded: true });
  }

  for (const seq of steps.slice(scenario === "stream" ? 6 : 2)) {
    const notice = await advance(seq);
    assert(notice.snapshot);
    const painted = await event(page, "view_drawn", { geometry_id: notice.snapshot.snapshot_id });
    pixelProof(painted);
    sampled.push(painted);
    assert((await state(page)).renderer_cache <= 2);
  }
  const final = sampled.at(-1);
  await switchView(page, "side", final.geometry_id);
  const ready = await event(page, "final_snapshot_interaction_ready", { geometry_id: final.geometry_id });
  pixelProof(ready);
  assert.equal((await state(page)).final_ready, true);
  await screenshot(page, "final");
  const timings_ms = sampled.map((e) => e.elapsed_ms - e.received_elapsed_ms).sort((a, b) => a - b);
  assert(timings_ms.every((ms) => ms >= 0));
  const n = timings_ms.length, midpoint = Math.floor(n / 2);
  const median = n % 2 ? timings_ms[midpoint] : (timings_ms[midpoint - 1] + timings_ms[midpoint]) / 2;
  return { ready, status: await state(page), timings_ms,
    latency: { n, median_ms: median, p95_ms: timings_ms[Math.ceil(n * .95) - 1] } };
}

async function review(page) {
  await event(page, "geometry_first_paint");
  const catalog = await page.evaluate(async () => (await (await fetch("/live.json")).json()).scene);
  const snapshot = catalog.snapshots.find((row) => row.reviews?.length);
  assert(snapshot, "the selected C package did not match D's exact projection");
  const eligible = catalog.sensor_replay.ticks.findIndex((tick) => tick.geometry_id === snapshot.snapshot_id &&
    BigInt(tick.cutoff_ns) >= BigInt(snapshot.reviews[0].cutoff_ns));
  assert(eligible >= 0);
  const jump = (index) => page.locator("#timeline").evaluate((input, pos) => {
    input.value = pos;
    input.dispatchEvent(new Event("input", { bubbles: true }));
  }, index);
  await page.locator("#live-mode").click();
  await jump(eligible);
  await chosen(page, { geometry_id: snapshot.snapshot_id });
  await selectView(page, "side");
  pixelProof(await event(page, "view_drawn", { geometry_id: snapshot.snapshot_id, view: "side" }));
  const assets = {};
  for (const layer of ["geometry", "reference", "support", "unknown", "ai", "repair", "completion"]) {
    await page.locator("#review-layer").selectOption(layer);
    assets[layer] = (await event(page, "review_layer_drawn", { layer, geometry_id: snapshot.snapshot_id })).url;
    assert(await page.locator("#review-media img").evaluate((image) => image.complete && image.naturalWidth > 0));
  }
  assert.equal(new Set(Object.values(assets)).size, Object.keys(assets).length);
  await screenshot(page, "c-layer");
  await page.locator("#review-layer").selectOption("off");
  assert(await page.locator("#review-media").isHidden());
  await switchView(page, "bev", snapshot.snapshot_id);
  await selectView(page, "side");
  await page.locator("#review-layer").selectOption("ai");
  await jump(0);
  await event(page, "review_layer_fallback", { layer: "ai" });
  assert(await page.locator("#review-media").isHidden());
  return { assets, geometry_id: snapshot.snapshot_id, source: snapshot.reviews[0] };
}

async function restart(page, setBlocking) {
  await event(page, "asset_error");
  assert(!(await events(page)).some((item) => item.type === "geometry_first_paint"));
  assert.match(await page.locator("#status").textContent(), /404|Failed|loading|加载/i);
  const failed = await events(page);
  setBlocking(false);
  await page.reload({ waitUntil: "domcontentloaded" });
  const restored = await event(page, "geometry_first_paint");
  pixelProof(restored);
  return { failed, restored };
}

async function main() {
  if (out) await mkdir(out, { recursive: true });
  const browser = await chromium.launch({
    executablePath: process.env.DIY_CHROMIUM ?? "/usr/bin/chromium", headless: true,
    args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
      "--disable-accelerated-video-decode"],
  });
  const context = await browser.newContext({ viewport: { width: 1120, height: 785 } });
  const external = [], pageErrors = [];
  let blockGeometry = scenario === "restart";
  await context.route("**/*", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (["http:", "https:"].includes(url.protocol) &&
        (url.origin !== origin.origin || request.method() !== "GET")) {
      external.push(request.url());
      return route.abort();
    }
    if (scenario === "stream" && url.pathname === "/live.json") await wait(135);
    if (blockGeometry && /\/static\.spz$/.test(url.pathname)) return route.fulfill({ status: 404 });
    return route.continue();
  });
  const page = await context.newPage();
  page.setDefaultTimeout(65000);
  page.on("pageerror", (error) => pageErrors.push(error.message));
  try {
    await page.goto(new URL("/sync?live=1&dpr=.35", origin).href, { waitUntil: "domcontentloaded" });
    let result;
    if (scenario === "review") result = await review(page);
    else if (scenario === "restart") result = await restart(page, (enabled) => { blockGeometry = enabled; });
    else if (scenario === "ready") {
      const first = await event(page, "geometry_first_paint");
      pixelProof(first);
      const trace = await page.evaluate(() => window.diySyncReplay.verifySequence());
      assert(trace.ready);
      const final = await event(page, "final_snapshot_interaction_ready");
      pixelProof(final);
      result = { first, trace };
    } else result = await stream(page, context);
    assert.deepEqual(pageErrors, []);
    assert.deepEqual(external, []);
    const receipt = { scenario, ...result, pageErrors, external, events: await events(page) };
    if (out) await writeFile(join(out, "events.json"), JSON.stringify(receipt, null, 2) + "\n");
    console.log(JSON.stringify({ ...receipt, events: receipt.events.length }));
  } catch (error) {
    const trace = await events(page).catch(() => []);
    if (out) await writeFile(join(out, "failed.json"), JSON.stringify({ trace, pageErrors, external }, null, 2));
    console.error("last events", trace.slice(-5), pageErrors);
    throw error;
  } finally {
    await browser.close();
  }
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
