const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const { mkdir } = require("node:fs/promises");
const { join, resolve } = require("node:path");
const { chromium } = require("playwright");

const base = process.env.DIY_URL || "http://127.0.0.1:8775";
const dExportUrl = process.env.DIY_D_URL;
const bExportUrl = process.env.DIY_B_URL;
const aExportUrl = process.env.DIY_A_URL;
const artifacts = process.env.DIY_ARTIFACTS && resolve(process.env.DIY_ARTIFACTS);
const directCDN = process.env.DIY_DIRECT_CDN === "1";
const handoffOnly = process.env.DIY_HANDOFF_ONLY === "1";
const digest = (bytes) => createHash("sha256").update(bytes).digest("hex");

async function inspect(page) {
  return page.evaluate(() => window.diyObserver.inspect());
}

function stateIs(page, expected) {
  return page.waitForFunction((fields) => {
    const actual = window.diyObserver?.inspect();
    return actual && Object.entries(fields).every(([name, value]) => actual[name] === value);
  }, expected);
}

async function jump(page, ...values) {
  await page.locator("#timeline").evaluate((el, steps) => {
    for (const index of steps) {
      el.value = index;
      el.dispatchEvent(new Event("input", { bubbles: true }));
    }
  }, values);
}

function snap(page, name) {
  return artifacts ? page.screenshot({ path: join(artifacts, name), fullPage: true }) : Promise.resolve();
}

async function checkObserver(browser) {
  const context = await browser.newContext({ viewport: { width: 1200, height: 800 } });
  const origin = new URL(base).origin;
  const errors = [], blocked = [], requests = [];
  await context.route("**/*", async (route) => {
    const request = route.request();
    if (new URL(request.url()).origin !== origin || request.method() !== "GET") {
      blocked.push(request.url());
      await route.abort();
    } else {
      const path = new URL(request.url()).pathname;
      requests.push(path);
      if (path === "/bundles/0/objects/f00011.spz") await route.fulfill({ status: 503 });
      else await route.continue();
    }
  });
  const page = await context.newPage();
  page.setDefaultTimeout(18000);
  page.on("pageerror", (error) => errors.push(error.message));
  const text = (id) => page.locator(`#${id}`).textContent();
  const click = (selector) => page.locator(selector).click();

  try {
    await page.goto(`${base}/?network=offline`);
    await stateIs(page, { status: "offline", slots: 0, desired: "street-000" });
    assert.match(await text("empty-detail"), /没有已确认缓存/);
    await jump(page, 3);
    await stateIs(page, { status: "offline", slots: 0, desired: "street-003" });
    assert.ok(!requests.some((url) => url.startsWith("/bundles/")));
    await snap(page, "00-empty-cache.png");
    await jump(page, 0);
    await click("#online");
    await stateIs(page, { current: "street-000", status: "ready" });
    const follow = (await inspect(page)).renderer;
    assert.match(follow.renderer, /SwiftShader/);
    assert.match(follow.webgl, /WebGL 2.0/);
    assert.equal(follow.staticSplats, 60000);
    assert.equal(follow.object, "objects/f00000.spz");
    assert.equal(follow.carGlb, false);
    assert.equal(await text("observed"), "1779999999010000013 ns · fixture_epoch_ns");
    assert.equal(await text("received"), "1779999999100000020 ns · fixture_epoch_ns");
    assert.match(await text("age"), /^\d+\.\d\d s$/);
    await page.locator("#mask-sample img").waitFor({ state: "visible" });
    const picture = await page.locator("#mask-sample img").evaluate((el) => {
      const surface = document.createElement("canvas");
      const ctx = surface.getContext("2d");
      ctx.drawImage(el, 0, 0);
      return ctx.getImageData(10, 10, 1, 1).data[0];
    });
    assert.ok(picture < 20);
    const followScreenshot = await page.locator(".viewport").screenshot();
    await snap(page, "01-follow.png");

    await click('[data-camera="side"]');
    await page.waitForFunction(() => {
      const r = window.diyObserver.inspect().renderer;
      return r.camera === "side" && Math.abs(r.eye[1] - 4.5) < .2;
    });
    await snap(page, "02-side.png");
    const side = (await inspect(page)).renderer;
    assert.notEqual(digest(await page.locator(".viewport").screenshot()), digest(followScreenshot));

    await click('[data-camera="top"]');
    await page.waitForFunction(() => window.diyObserver.inspect().renderer.eye[1] > 42);
    await snap(page, "03-top.png");
    const top = (await inspect(page)).renderer;
    await click('[data-camera="free"]');
    assert.equal((await inspect(page)).renderer.camera, "free");
    await click('[data-camera="tesla"]');

    await click('[data-mode="original"]');
    await page.locator("#media-view img").waitFor({ state: "visible" });
    assert.equal(await page.locator("#media-view img").evaluate((el) => el.naturalWidth), 640);
    assert.match(await text("provenance"), /合成演示 · 原始前视/);
    await snap(page, "04-original.png");
    await click('[data-mode="geometry"]');
    await jump(page, 1);
    await stateIs(page, { current: "street-001" });
    assert.equal((await inspect(page)).renderer.object, "objects/f00001.spz");
    await page.locator("#mask-sample video").waitFor({ state: "visible" });
    const clip = await page.locator("#mask-sample video").evaluate((el) => {
      const surface = document.createElement("canvas");
      const ctx = surface.getContext("2d");
      ctx.drawImage(el, 0, 0);
      return { width: el.videoWidth, height: el.videoHeight, pixel: ctx.getImageData(10, 10, 1, 1).data[0] };
    });
    assert.deepEqual([clip.width, clip.height], [320, 180]);
    assert.ok(clip.pixel > 235, "inverse mask has white unknown background");
    assert.match(await text("mask-status"), /视频掩码 · 白色为未知/);
    await snap(page, "05-video-mask.png");

    assert.equal(await page.locator('[data-mode="ai_repair"]').isDisabled(), true);
    await page.locator("#ai").check();
    await click('[data-mode="ai_repair"]');
    await page.locator("#media-view img").waitFor({ state: "visible" });
    assert.match(await text("provenance"), /合成演示 · AI 修复/);
    assert.match(await text("completed"), /fixture_epoch_ns/);
    assert.notEqual(await text("completed"), await text("observed"));
    await click('[data-mode="ai_completion"]');
    await page.locator("#media-view img").waitFor({ state: "visible" });
    assert.match(await text("provenance"), /AI 补全/);
    assert.match(await text("mask-status"), /未知/);
    await snap(page, "06-ai.png");
    await page.locator("#ai").uncheck();
    assert.match(await text("provenance"), /几何重建/);
    await jump(page, 2);
    await stateIs(page, { current: "street-002" });
    assert.match(await text("mask-status"), /未知 · 掩码格式或极性不支持/);
    await page.locator("#ai").check();
    await click('[data-mode="ai_completion"]');
    assert.match(await page.locator("#media-view").textContent(), /未知/);
    assert.equal(await text("age"), "未知");
    await page.locator("#ai").uncheck();

    await page.locator("#profile").selectOption("reorder");
    await jump(page, 6, 6, 7);
    await stateIs(page, { current: "street-007", confirmed: "street-007", status: "ready" });
    await page.waitForFunction(() => window.diyObserver.inspect().discarded >= 1);
    assert.match(await text("events"), /同一快照请求已合并/);
    assert.equal((await inspect(page)).renderer.object, "objects/f00007.spz");
    assert.match(await text("mask-status"), /未知 · 未提供/);
    await page.locator("#profile").selectOption("timeout");
    await jump(page, 8);
    await stateIs(page, { status: "timeout", current: "street-007" });
    const timeout = await text("roundtrip");

    await page.locator("#profile").selectOption("normal");
    await jump(page, 11);
    await stateIs(page, { status: "failed", current: "street-007" });
    assert.match(await text("network-status"), /Dynamic SPZ HTTP 503/);

    await page.locator("#profile").selectOption("reorder");
    await page.evaluate(() => {
      const timeline = document.querySelector("#timeline");
      timeline.value = 9;
      timeline.dispatchEvent(new Event("input", { bubbles: true }));
      document.querySelector("#online").click();
    });
    await stateIs(page, { status: "offline", current: "street-007", confirmed: "street-007" });
    await jump(page, 10);
    assert.equal((await inspect(page)).current, "street-007");
    await jump(page, 1);
    await stateIs(page, { current: "street-001", confirmed: "street-007" });
    assert.match(await text("current"), /历史回看/);
    await click("#draft");
    const draft = JSON.parse(await text("draft-json"));
    assert.equal(draft.snapshot_id, "street-001");
    assert.equal(draft.map_frame, "fixture_map");
    assert.equal(Date.parse(draft.expires_at) - Date.parse(draft.created_at), 30_000);
    await snap(page, "07-offline-history.png");

    await page.locator("#profile").selectOption("normal");
    await click("#online");
    await click("#play");
    await page.waitForFunction(() => window.diyObserver.inspect().current !== "street-001");
    await click("#play");
    const stopped = (await inspect(page)).current;
    await page.waitForTimeout(350);
    assert.equal((await inspect(page)).current, stopped, "pause freezes the visible frame");
    await jump(page, 0);
    await stateIs(page, { current: "street-000", confirmed: "street-007" });

    await page.locator("#scene").selectOption("cutoff");
    await stateIs(page, { current: "cutoff-000", activeBundle: 1, scope: "cutoff" });
    const cut1 = (await inspect(page)).renderer;
    assert.equal(cut1.staticSplats, 51505);
    assert.ok(!requests.some((url) => /^\/bundles\/[23]\//.test(url)));
    await jump(page, 1);
    await stateIs(page, { current: "cutoff-009", activeBundle: 2 });
    const cut2 = (await inspect(page)).renderer;
    assert.equal(cut2.staticSplats, 60000);
    await snap(page, "08-cutoff.png");
    await click("#online");
    await jump(page, 2);
    await stateIs(page, { current: "cutoff-009", confirmed: "cutoff-009", status: "offline" });
    await jump(page, 0);
    await stateIs(page, { current: "cutoff-000", activeBundle: 1, confirmed: "cutoff-009" });
    assert.ok(!requests.some((url) => url.startsWith("/bundles/3/")));
    assert.deepEqual(errors, []);
    assert.deepEqual(blocked, []);
    assert.deepEqual((await inspect(page)).renderer.errors, []);

    console.log("Software renderer", JSON.stringify({ renderer: follow.renderer, webgl: follow.webgl,
      staticSplats: follow.staticSplats, dynamicObject: follow.object, carGlb: follow.carGlb }));
    console.log("Camera eyes", JSON.stringify({ follow: follow.eye, side: side.eye, top: top.eye }));
    console.log("Mask and timeout", JSON.stringify({ pngUnknownPixel: picture, video: clip, timeout }));
    console.log("Cutoff bundles", JSON.stringify({ firstSplats: cut1.staticSplats, secondSplats: cut2.staticSplats }));
    console.log("Chromium PASS: empty cache, 3D presets, original, PNG/MP4 masks, AI toggle, duplicate/reorder, timeout, offline history, draft, pause, cutoff isolation");
  } catch (error) {
    console.error("Last observer state", JSON.stringify(await inspect(page)), "page errors", errors);
    await snap(page, "failure.png");
    throw error;
  } finally {
    await context.close();
  }
}

async function checkUpstream(browser) {
  const context = await browser.newContext({ viewport: { width: 900, height: 640 } });
  const failures = [];
  if (!directCDN) {
    await context.route("https://cdn.jsdelivr.net/npm/**", async (route) => {
      const url = new URL(route.request().url()).pathname;
      const mapped = url.replace("/npm/three@0.180.0/", "/deps/three/")
        .replace("/npm/@sparkjsdev/spark@2.4.0/", "/deps/spark/");
      if (!mapped.startsWith("/deps/")) throw new Error(`Unexpected upstream dependency ${url}`);
      const response = await context.request.get(new URL(mapped, base).href);
      await route.fulfill({ response, headers: { ...response.headers(), "access-control-allow-origin": "*" } });
    });
  }
  const page = await context.newPage();
  page.on("requestfailed", (request) => failures.push([request.url(), request.failure()?.errorText]));
  try {
    await page.goto(`${base}/upstream/viewer3d.html?d=/bundles/0&car=0&traffic=0&play=0&dpr=1`);
    await page.waitForFunction(() => window.__fsd?.ready && window.__fsd.frames > 5, {}, { timeout: 15000 });
    await page.locator("#bTop").click();
    await page.locator("#play").click();
    await page.waitForFunction(() => window.__fsd.t > .3);
    await page.locator("#play").click();
    const info = await page.evaluate(() => {
      const { errors, nStatic, frames, t, objSwaps } = window.__fsd;
      return { errors, nStatic, frames, t, objSwaps };
    });
    assert.deepEqual(info.errors, []);
    assert.equal(info.nStatic, 60000);
    assert.ok(info.objSwaps > 0);
    await snap(page, directCDN ? "09-upstream-cdn.png" : "09-upstream.png");
    console.log("Original HTML", directCDN ? "direct CDN" : "pinned local import mirror", JSON.stringify(info));
  } catch (error) {
    console.error("Original HTML request failures", JSON.stringify(failures));
    throw error;
  } finally {
    await context.close();
  }
}

async function checkDExport(browser) {
  const context = await browser.newContext({ viewport: { width: 1000, height: 720 } });
  const page = await context.newPage();
  page.setDefaultTimeout(18000);
  try {
    await page.goto(dExportUrl);
    const first = "yard-run@1796100000000000123";
    const second = "yard-run@1796100000125000130";
    await stateIs(page, { current: first, activeBundle: 0, scope: "cutoff" });
    const initial = (await inspect(page)).renderer;
    assert.equal(initial.staticSplats, 5860);
    assert.equal(await page.locator("#age").textContent(), "未知");
    assert.match(await page.locator("#observed").textContent(), /1796100000000000123 ns · fixture_capture_ns/);
    await jump(page, 1);
    await stateIs(page, { current: second, activeBundle: 1, confirmed: second });
    const latest = (await inspect(page)).renderer;
    assert.equal(latest.staticSplats, 9824);
    assert.equal(latest.object, "objects/f00000.spz");
    assert.equal(await page.locator("#t").textContent(), "0.1250 s");
    await page.locator('[data-camera="side"]').click();
    await page.locator("#mask-sample img").waitFor({ state: "visible" });
    const sideMask = await page.locator("#mask-sample img").getAttribute("src");
    assert.match(await page.locator("#mask-status").textContent(), /侧视投影/);
    await page.locator('[data-camera="top"]').click();
    await page.locator("#mask-sample img").waitFor({ state: "visible" });
    assert.notEqual(await page.locator("#mask-sample img").getAttribute("src"), sideMask);
    assert.match(await page.locator("#mask-status").textContent(), /鸟瞰投影/);
    await snap(page, "10-d-cutoff.png");
    await page.locator('[data-mode="original"]').click();
    await page.locator("#media-view img").waitFor({ state: "visible" });
    assert.equal(await page.locator("#media-view img").evaluate((el) => el.naturalWidth), 128);
    assert.match(await page.locator("#observed").textContent(), /1796100000125000130 ns · fixture_capture_ns/);
    await page.locator("#online").click();
    await jump(page, 0);
    await stateIs(page, { current: first, activeBundle: 0, confirmed: second, online: false });
    assert.match(await page.locator("#current").textContent(), /历史回看/);
    console.log("D published artifacts PASS", JSON.stringify({ first, second, staticSplats: [initial.staticSplats, latest.staticSplats], t: "0.1250 s", clock: "fixture_capture_ns", age: "unknown" }));
  } finally {
    await context.close();
  }
}

async function checkBExport(browser) {
  const context = await browser.newContext({ viewport: { width: 1000, height: 720 } });
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  try {
    await page.goto(bExportUrl);
    await stateIs(page, { current: "fixture-1", scope: "cutoff" });
    const displayed = (await inspect(page)).renderer;
    assert.equal(displayed.staticSplats, 4);
    await page.locator('[data-camera="side"]').click();
    await page.locator("#mask-sample img").waitFor({ state: "visible" });
    const text = (id) => page.locator(`#${id}`).textContent();
    assert.match(await text("provenance"), /合成演示.*历史产物/);
    assert.match(await text("mask-status"), /侧视投影.*白色为已观测/);
    assert.equal(await text("observed"), "1799999999100000124 ns · synthetic_rig_ns");
    assert.equal(await text("completed"), "1796119261542823984 ns · unix_epoch_ns");
    assert.equal(await text("age"), "未知");
    assert.match(await page.locator("#current").getAttribute("title"), /front-wide-1/);
    await snap(page, "11-b-d-handoff.png");
    assert.deepEqual(errors, []);
    console.log("B → D → E published artifacts PASS", JSON.stringify({ snapshot: "fixture-1",
      staticSplats: displayed.staticSplats, observed: await text("observed"), completed: await text("completed"),
      mask: await text("mask-status") }));
  } finally {
    await context.close();
  }
}

async function checkAExport(browser) {
  const context = await browser.newContext({ viewport: { width: 1000, height: 700 } });
  const page = await context.newPage();
  page.setDefaultTimeout(25000);
  try {
    await page.goto(`${aExportUrl}/?dpr=0.55`);
    const catalog = await (await context.request.get(`${aExportUrl}/library.json`)).json();
    const scene = catalog.scenes[0];
    assert.equal(scene.scene_id, "diy-procedural-street");
    assert.equal(scene.snapshots.length, 12);
    const parent = "955feae4d32c38e9c2f3c165f08e7224aed45e4493d5b06f062199f9e24df864";
    assert.equal(scene.snapshots[3].parent_snapshot_id, parent);
    await stateIs(page, { current: `${parent}@f00000`, scope: "offline_full_sequence" });
    const renderer = (await inspect(page)).renderer;
    assert.equal(renderer.staticSplats, 128558);
    await jump(page, 3);
    await stateIs(page, { current: `${parent}@f00003` });
    assert.equal((await inspect(page)).renderer.object, "objects/f00004.spz");
    const text = (id) => page.locator(`#${id}`).textContent();
    assert.match(await text("scope"), /几何可含后时段资料/);
    assert.equal(await text("observed"), "333333333 ns · synthetic_scene_elapsed");
    await page.locator('[data-mode="original"]').click();
    await page.locator("#media-view img").waitFor({ state: "visible" });
    assert.equal(await text("observed"), "250000000 ns · synthetic_scene_elapsed");
    assert.equal(await text("age"), "未知");
    await page.locator('[data-mode="geometry"]').click();
    const [viewportWidth, contentWidth] = await page.evaluate(() => [innerWidth, document.documentElement.scrollWidth]);
    assert.equal(contentWidth, viewportWidth, "A snapshot IDs fit in the visible layout");
    await snap(page, "12-a-export.png");
    console.log("A published producer → E PASS", JSON.stringify({ parent, renderedFrames: scene.snapshots.length,
      staticSplats: renderer.staticSplats, rawFrameNs: "250000000", nearestDynamicFrame: "f00004",
      geometryFrameNs: "333333333" }));
  } finally {
    await context.close();
  }
}

async function main() {
  if (artifacts) await mkdir(artifacts, { recursive: true });
  const browser = await chromium.launch({
    executablePath: process.env.DIY_CHROMIUM || undefined,
    headless: true,
    args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
      "--disable-accelerated-video-decode"],
  });
  try {
    if (!directCDN) {
      if (!handoffOnly) await checkObserver(browser);
      if (aExportUrl) await checkAExport(browser);
      if (dExportUrl) await checkDExport(browser);
      if (bExportUrl) await checkBExport(browser);
    }
    if (!handoffOnly) await checkUpstream(browser);
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
