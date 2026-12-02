const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const { mkdir, readFile, writeFile } = require("node:fs/promises");
const path = require("node:path");
const { parseArgs } = require("node:util");
const { chromium } = require("playwright");

const { values: args } = parseArgs({ options: {
  url: { type: "string" }, out: { type: "string" }, lock: { type: "string" },
  eye: { type: "string", default: "18,7,26" }, target: { type: "string", default: "18,0,0" },
} });
const sha = (data) => createHash("sha256").update(data).digest("hex");
const pose = { eye: args.eye.split(",").map(Number), target: args.target.split(",").map(Number) };
assert(Object.values(pose).every((v) => v.length === 3 && v.every(Number.isFinite)));
const localUrl = (p) => new URL(p, args.url).href;
async function get(p) {
  const response = await fetch(localUrl(p));
  if (!response.ok) throw Error(p + " HTTP " + response.status);
  return response;
}

async function run() {
  await mkdir(args.out, { recursive: true });
  const doc = await (await get("/live.json")).json();
  const scene = doc.scene, replay = scene.sensor_replay;
  let canvas = [384, 216];
  let lock;
  if (args.lock) {
    lock = JSON.parse(await readFile(args.lock, "utf8"));
    assert.equal(lock.scene, scene.scene_id);
    pose.basis = "world_flu";
    pose.eye = lock.eye_world_flu; pose.target = lock.target_world_flu;
    canvas = lock.canvas;
  }
  const snaps = [scene.snapshots[0], scene.snapshots[Math.floor(scene.snapshots.length / 2)], scene.snapshots.at(-1)];
  assert.equal(new Set(snaps.map((s) => s.snapshot_id)).size, 3);
  const ticks = snaps.map((s) => replay.ticks.find((t) => t.geometry_id === s.snapshot_id && t.cutoff_ns === s.cutoff.ns));
  const photos = ticks.map((t) => t.originals[replay.primary_camera_id]);
  const save = (name, value) => writeFile(path.join(args.out, name), value);
  const inputs = [];
  for (const [i, s] of snaps.entries()) {
    const bytes = Buffer.from(await (await get(replay.originals[photos[i]].media.url)).arrayBuffer());
    await save("source-" + i + ".png", bytes);
    const bundle = "/bundles/" + s.bundle + "/";
    const timeline = await (await get(bundle + "timeline.json")).json();
    const spz = Buffer.from(await (await get(bundle + "static.spz")).arrayBuffer());
    inputs.push({ snapshot: s.snapshot_id, bundle: s.bundle, cutoff_ns: s.cutoff.ns, source_id: photos[i],
      source_ns: replay.originals[photos[i]].captured_at_ns, source_sha256: sha(bytes), spz_sha256: sha(spz),
      frame_index: s.frame_index, ego_pose: timeline.frames[s.frame_index].T_we, splats: timeline.n_static });
  }
  if (lock?.snapshots) assert.deepEqual(inputs.map((s) => s.spz_sha256), Object.values(lock.snapshots));
  function publication(indices) {
    const i = indices.at(-1);
    return { ...doc, revision: i + 1, sequence: i, cutoff_ns: snaps[i].cutoff.ns,
      final_snapshot_id: i === 2 ? snaps[i].snapshot_id : null,
      scene: { ...scene, snapshots: indices.map((j) => snaps[j]),
        sensor_replay: { ...replay, ticks: indices.map((j) => ticks[j]),
          originals: Object.fromEntries(indices.map((j) => [photos[j], replay.originals[photos[j]]])) } } };
  }
  const rows = [], trials = [];
  const browser = await chromium.launch({ executablePath: process.env.DIY_CHROMIUM || "/usr/bin/chromium",
    headless: true, args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });
  try {
    for (const start of [0, 1, 2, null]) {
      const context = await browser.newContext({ viewport: { width: 900, height: 640 } });
      const page = await context.newPage();
      page.setDefaultTimeout(90000);
      const loads = [], errors = [], jobs = [];
      page.on("pageerror", (e) => errors.push(e.message));
      page.on("response", (response) => {
        const m = new URL(response.url()).pathname.match(/^\/bundles\/(\d+)\/static\.spz$/);
        if (m && response.ok()) jobs.push(response.body().then((bytes) => loads.push({ bundle: Number(m[1]), sha256: sha(bytes) })));
      });
      let indices = [start ?? 0];
      await page.route("**/live.json", (route) => route.fulfill({ json: publication(indices) }));
      await page.addInitScript(([width, height]) => {
        if (window === top) document.addEventListener("DOMContentLoaded", () => {
          Object.assign(document.querySelector("#geometry").style, { width: width + "px", height: height + "px", maxHeight: "none" });
        });
      }, canvas);
      await page.goto(localUrl("/sync?live=1&quiet=1&renderer=resident&anchor=vehicle&dpr=1"));
      const wait = async (i) => {
        await page.waitForFunction(({ id, photo }) => {
          const current = window.diySyncReplay?.inspect().current;
          const bridge = document.querySelector("#geometry iframe.active")?.contentWindow.diyObserverBridge;
          return current?.geometry_id === id && current.frame_id === photo && bridge?.info().snapshot === id;
        }, { id: snaps[i].snapshot_id, photo: photos[i] });
      };
      const capture = async (i, label) => {
        await wait(i);
        const result = await page.evaluate(async (pose) => {
          const active = document.querySelectorAll("#geometry iframe.active");
          const row = await active[0].contentWindow.diyObserverBridge.auditSideView(pose);
          return { ...row, iframes: document.querySelectorAll("#geometry iframe").length, active_iframes: active.length,
            selected: window.diySyncReplay.inspect().current };
        }, pose);
        const { image, background, ...row } = result;
        assert.equal(row.snapshot, inputs[i].snapshot);
        assert.deepEqual(row.ego_pose, inputs[i].ego_pose);
        assert.equal(row.frame_index, inputs[i].frame_index);
        assert.deepEqual([row.width, row.height], canvas);
        assert.equal(row.active_iframes, 1);
        assert.equal(row.renderers.length, 1);
        assert.equal(row.mounted.length, 1);
        assert.equal(row.mounted[0].layer, "static");
        assert.equal(row.mounted[0].snapshot, row.snapshot);
        assert.deepEqual(row.mapping, [{ uuid: row.mounted[0].uuid, snapshot: row.snapshot, count: inputs[i].splats }]);
        assert.match(row.renderer, /swiftshader/i);
        const img = Buffer.from(image, "base64"), bg = Buffer.from(background, "base64");
        await save(label + ".png", img);
        await save(label + "-off.png", bg);
        rows.push({ label, input: i, ...row, png_sha256: sha(img), spark_off_png_sha256: sha(bg) });
        console.log(label, row.snapshot, row.mapping[0].count, sha(img));
      };
      if (start !== null) {
        await capture(start, "single-" + start);
      } else {
        for (let i = 0; i < 3; i++) {
          if (i) indices = [...indices, i];
          await capture(i, "switch-" + i);
        }
        await page.locator("#live-mode").click();
        const seek = (index) => page.locator("#timeline").evaluate((slider, value) => {
          slider.value = String(value); slider.dispatchEvent(new Event("input", { bubbles: true }));
        }, index);
        await seek(1);
        await capture(1, "history-1");
        const same = await page.evaluate(() => window.diySyncReplay.events().length);
        await seek(1);
        await page.waitForFunction((n) => window.diySyncReplay.events().slice(n).some((e) =>
          e.type === "selection_committed" || e.type === "view_drawn"), same);
        await capture(1, "repeat-1");
        await page.locator("#live-mode").click();
        await capture(2, "resume-2");
      }
      await Promise.all(jobs);
      assert.deepEqual([...new Set(loads.map((l) => l.bundle))].sort(), indices.map((i) => snaps[i].bundle).sort());
      for (const l of loads) assert.equal(l.sha256, inputs.find((s) => s.bundle === l.bundle).spz_sha256);
      assert.deepEqual(errors, []);
      trials.push({ start, loads, errors });
      await context.close();
    }
    await save("audit.json", JSON.stringify({ scene_id: scene.scene_id, browser: browser.version(),
      pose, inputs, rows, trials }, null, 2) + "\n");
  } finally {
    await browser.close();
  }
}
run().catch((error) => { console.error(error); process.exitCode = 1; });
