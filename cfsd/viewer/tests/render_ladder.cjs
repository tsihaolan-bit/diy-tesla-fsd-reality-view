const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const { mkdir, writeFile } = require("node:fs/promises");
const path = require("node:path");
const { parseArgs, promisify } = require("node:util");
const execFile = promisify(require("node:child_process").execFile);
const { chromium } = require("playwright");

const { values: args } = parseArgs({ options: {
  url: { type: "string", default: "http://127.0.0.1:18972" }, out: { type: "string", default: "render-ladder" },
  hardware: { type: "boolean" }, sizes: { type: "string" }, modes: { type: "string", default: "bundle,resident" },
  chromium: { type: "string" }, period: { type: "string", default: "1034" },
} });
const period = Number(args.period);
assert(period >= 20 && period <= 10000);
const expected = [
  "108b1e92c5a63076b5554657878e6a36e3487a6b7f000c47042a2ff7fc91464d",
  "58431ac1c510d6313d5dfa237983dd93f9d74b513a99f8c24f92799724b00579",
  "ddd0fff21c5a74b882a2aded7aeade1c3aae10127e84b013a35b19e27af37443",
  "acaedbfbe2d9fd1a81940f8e1cccebb19e29bc3030fc4aaf68df93c322c08e98",
  "b5dbe0d09d8e0e5bc93254e79be019fc54144d8da26a393b7d4d7cdbdb9c322c",
  "5dfd9fa29fa37d06864e92931e39e4c1882bcf1d376bae9b063bad237b7c2f1c",
];
const mono = () => Number(process.hrtime.bigint()) / 1e6;
const save = (name, data) => writeFile(path.join(args.out, name), JSON.stringify(data, null, 2) + "\n");
async function get(url) {
  const res = await fetch(new URL(url, args.url));
  if (!res.ok) throw new Error(url + " HTTP " + res.status);
  return res;
}
async function board() {
  const { stdout } = await execFile("nvidia-smi", [
    "--query-gpu=uuid,name,memory.used,memory.total", "--format=csv,noheader,nounits",
  ], { timeout: 5000 });
  const rows = stdout.trim().split(/\r?\n/).map((line) => line.split(/,\s*/));
  const row = rows.find((r) => /RTX 4090/i.test(r[1]));
  assert(row, "nvidia-smi did not identify an RTX 4090");
  return { host_ms: mono(), uuid: row[0], name: row[1], used_MiB: Number(row[2]), total_MiB: Number(row[3]) };
}

function prefix(doc, index) {
  const scene = doc.scene, snapshots = scene.snapshots.slice(0, index + 1);
  const last = snapshots.at(-1), cut = BigInt(last.cutoff.ns);
  const replay = scene.sensor_replay;
  const ticks = replay.ticks.filter((tick) => BigInt(tick.cutoff_ns) <= cut);
  const originals = Object.fromEntries(Object.entries(replay.originals).filter(([, f]) => BigInt(f.captured_at_ns) <= cut));
  return { ...doc, revision: index + 1, sequence: 8 * index, cutoff_ns: String(cut),
    final_snapshot_id: index === expected.length - 1 ? last.snapshot_id : null,
    scene: { ...scene, snapshots, sensor_replay: { ...replay, ticks, originals } } };
}

async function trial(doc, poses, mode, width, height) {
  const id = mode + "-" + width + "x" + height;
  const result = { mode, width, height, backend: args.hardware ? "hardware" : "software",
    scene: doc.scene.scene_id, spz_sha256: expected, configured_period_ms: period, releases: [], board_samples: [] };
  const launch = { headless: true, args: args.hardware ? ["--enable-gpu", ...(process.platform === "win32" ? ["--use-angle=d3d11"] : [])] :
    ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] };
  if (args.hardware) launch.channel = "chromium";
  if (args.chromium) launch.executablePath = args.chromium;
  else if (!args.hardware && process.platform === "linux") launch.executablePath = "/usr/bin/chromium";
  let page, browser, sampler, publisher;
  try {
    if (args.hardware) result.board_samples.push(await board());
    browser = await chromium.launch(launch);
    result.browser = browser.version();
    page = await browser.newPage({ viewport: { width: Math.max(800, width + 100), height: Math.max(600, height + 120) } });
    page.setDefaultTimeout(120000);
    const verified = new Map();
    const hashJobs = [];
    page.on("response", (response) => {
      const match = new URL(response.url()).pathname.match(/^\/bundles\/(\d+)\/static\.spz$/);
      if (!match || !response.ok()) return;
      const i = doc.scene.snapshots.findIndex((snapshot) => String(snapshot.bundle) === match[1]);
      hashJobs.push(response.body().then((data) => {
        verified.set(i, createHash("sha256").update(data).digest("hex"));
      }).catch(() => {})); // Superseded requests need not finish.
    });
    let index = 0, sampling = false;
    if (args.hardware) sampler = setInterval(async () => {
      if (sampling) return;
      sampling = true;
      try { result.board_samples.push(await board()); } catch (e) { result.sampler_error = e.message; }
      finally { sampling = false; }
    }, 1000);
    await page.addInitScript(({ width, height }) => {
      if (window !== top) return;
      window.motionFrames = [];
      addEventListener("diy:motion_frame", (e) => window.motionFrames.push(e.detail));
      document.addEventListener("DOMContentLoaded", () => {
        const el = document.querySelector("#geometry");
        el.style.width = width + "px"; el.style.height = height + "px";
        el.style.maxHeight = "none";
      });
    }, { width, height });
    const release = () => result.releases.push({ snapshot: doc.scene.snapshots[index].snapshot_id, host_ms: mono() });
    const states = doc.scene.snapshots.map((_, i) => JSON.stringify(prefix(doc, i)));
    await page.route("**/live.json", (route) => route.fulfill({ contentType: "application/json", body: states[index] }));
    release();
    await page.goto(new URL("/sync?live=1&quiet=1&anchor=vehicle&dpr=1&hz=60&renderer=" + mode, args.url).href);
    await page.waitForFunction(() => window.diySyncReplay?.events().some((e) => e.type === "geometry_first_paint"));
    const first = await page.evaluate(() => window.diySyncReplay.events().find((e) => e.type === "geometry_first_paint"));
    result.renderer = first.renderer;
    assert(args.hardware ? /RTX\s*4090/i.test(first.renderer) && !/swiftshader|llvmpipe/i.test(first.renderer) :
      /swiftshader/i.test(first.renderer), "renderer identity: " + first.renderer);
    const before = mono();
    const pageClock = await page.evaluate(() => performance.now());
    const after = mono();
    const offset = (before + after) / 2 - pageClock;
    result.clock_uncertainty_ms = (after - before) / 2;
    await page.evaluate(() => window.diySyncReplay.measureMotion(true));
    publisher = setInterval(() => {
      index++;
      release();
      if (index === states.length - 1) clearInterval(publisher);
    }, period);
    await page.waitForFunction((id) => window.diySyncReplay.events().some((e) =>
      e.type === "view_drawn" && e.geometry_id === id), doc.final_snapshot_id);
    await page.waitForFunction(() => {
      const frames = window.motionFrames;
      return frames.length >= 31 && frames.at(-1).time_ms - frames[0].time_ms >= 15000;
    });
    await page.evaluate(() => window.diySyncReplay.measureMotion(false));
    result.frames = await page.evaluate(() => window.motionFrames);
    const frames = result.frames;
    assert(new Set(frames.map((f) => f.eye.join(","))).size >= 4, "camera did not move");
    const times = frames.slice(1).map((f, i) => f.time_ms - frames[i].time_ms).sort((a, b) => a - b);
    const percentile = (q) => times[Math.ceil(q * times.length) - 1];
    result.moving_frame_ms = { intervals: times.length, p50: percentile(.5), p95: percentile(.95), max: times.at(-1) };
    const events = await page.evaluate(() => window.diySyncReplay.events());
    await Promise.all(hashJobs);
    result.fetched_spz_sha256 = Object.fromEntries(verified);
    result.paints = events.filter((e) => e.type === "view_drawn").map((e) => {
      const i = result.releases.findIndex((r) => r.snapshot === e.geometry_id);
      assert(i >= 0 && e.rendered_snapshot_id === e.geometry_id && e.changed_pixels > 0 && e.render_path === mode);
      assert.equal(verified.get(i), expected[i], "rendered SPZ response checksum");
      assert.equal(e.rendered_frame_index, doc.scene.snapshots[i].frame_index);
      assert.deepEqual(e.rendered_ego_pose, poses[i]);
      const tick = doc.scene.sensor_replay.ticks.find((t) => t.cutoff_ns === e.cutoff_ns);
      assert.equal(tick.originals[e.sensor_id], e.frame_id);
      assert(e.width === width && e.height === height, "unexpected drawing buffer " + e.width + "x" + e.height);
      return { ...e, spz_sha256: expected[i], release_to_pixel_ms: e.elapsed_ms + offset - result.releases[i].host_ms };
    });
    assert.equal(result.paints[0].geometry_id, doc.scene.snapshots[0].snapshot_id);
    assert.equal(result.paints.at(-1).geometry_id, doc.final_snapshot_id);
    result.renderer = result.paints.at(-1).renderer;
    assert(args.hardware ? /RTX\s*4090/i.test(result.renderer) && !/swiftshader|llvmpipe/i.test(result.renderer) :
      /swiftshader/i.test(result.renderer), "renderer identity: " + result.renderer);
    result.first_open_ms = result.paints[0].elapsed_ms;
    result.map_publication_hz = (states.length - 2) * 1000 / (result.releases.at(-1).host_ms - result.releases[1].host_ms);
    result.visible_maps = new Set(result.paints.map((e) => e.geometry_id)).size;
    result.cache = await page.evaluate(() => document.querySelector("#geometry iframe.active").contentWindow.diyObserverBridge.info());
    if (mode === "resident") assert(result.cache.resident_meshes <= 2 && result.cache.resident_meshes > 0);
    if (args.hardware) {
      await page.frameLocator("#geometry iframe.active").locator("canvas#gl").screenshot({
        path: path.join(args.out, id + "-geometry.png"),
      });
      result.peak_board_used_MiB = Math.max(...result.board_samples.map((sample) => sample.used_MiB));
    }
    result.status = "passed";
  } catch (e) {
    result.status = "failed"; result.error = e.message;
    if (page) result.events = await page.evaluate(() => window.diySyncReplay?.events()).catch(() => []);
    process.exitCode = 1;
  } finally {
    clearInterval(publisher); clearInterval(sampler);
    await browser?.close();
    await save(id + ".json", result);
    console.log(id, result.status, result.error || JSON.stringify(result.moving_frame_ms));
  }
}

async function main() {
  await mkdir(args.out, { recursive: true });
  const doc = await (await get("/live.json")).json();
  assert.equal(doc.scene.scene_id, "kitti-raw-0009");
  assert.equal(doc.scene.snapshots.length, expected.length);
  const poses = [];
  for (const [i, snapshot] of doc.scene.snapshots.entries()) {
    const timeline = await (await get("/bundles/" + snapshot.bundle + "/timeline.json")).json();
    assert.equal(timeline.title, snapshot.snapshot_id);
    poses.push(timeline.frames[snapshot.frame_index].T_we);
    const res = await get("/bundles/" + snapshot.bundle + "/static.spz");
    assert.equal(createHash("sha256").update(Buffer.from(await res.arrayBuffer())).digest("hex"), expected[i]);
  }
  const sizes = args.sizes || (args.hardware ? "640x360,1280x720,1920x1080,2560x1440" : "320x180,640x360");
  for (const size of sizes.split(",")) {
    assert(/^\d+x\d+$/.test(size));
    const [width, height] = size.split("x").map(Number);
    for (const mode of args.modes.split(",")) {
      assert(["bundle", "resident"].includes(mode));
      await trial(doc, poses, mode, width, height);
    }
  }
}
main().catch((e) => { console.error(e); process.exitCode = 1; });
