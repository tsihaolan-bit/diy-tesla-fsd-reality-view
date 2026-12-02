const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const { open, mkdir, readFile, writeFile } = require("node:fs/promises");
const { join, resolve } = require("node:path");
const { chromium } = require("playwright");

const params = ["DIY_R5_PACKETS", "DIY_R5_A_PACKAGE", "DIY_R5_OUT", "DIY_R5_FINAL", "DIY_R5_DELAY"];
for (const name of params) assert(process.env[name] !== undefined, `Set ${name}`);
const delay = Number(process.env.DIY_R5_DELAY);
const quiet = process.env.DIY_R5_QUIET === "1";
const root = resolve(process.env.DIY_R5_OUT);
const trace = join(root, "transport.jsonl");
const live = join(root, "d");
const py = process.env.DIY_R5_PYTHON || "python3";
const ms = (a, b) => Number(BigInt(a) - BigInt(b)) / 1e6;
const mono = () => process.hrtime.bigint();
const events = (page) => page.evaluate(() => window.diySyncReplay.events());
const current = (page) => page.evaluate(() => window.diySyncReplay.inspect().current);

async function start(name, args, streamed = false) {
  const log = await open(join(root, name + ".log"), "wx");
  const process = spawn(py, ["-B", ...args], {
    stdio: ["ignore", streamed ? "pipe" : log.fd, log.fd],
  });
  await log.close();
  return process;
}

function ended(child) {
  return new Promise((resolve, reject) => {
    child.once("error", reject);
    child.once("exit", (code) => code === 0 ? resolve() : reject(new Error(`Child exited ${code}`)));
  });
}

async function calibrate(page) {
  const samples = [];
  for (let i = 0; i < 7; i++) {
    const a = mono();
    const browser = await page.evaluate(() => performance.now());
    const b = mono();
    samples.push({ offset_ns: ((a + b) / 2n - BigInt(Math.round(browser * 1e6))).toString(),
      uncertainty_ms: ms(b, a) / 2 });
  }
  return samples.sort((a, b) => a.uncertainty_ms - b.uncertainty_ms)[0];
}

async function drawn(page, type, expected = {}, offset = 0, timeout = 75000) {
  const handle = await page.waitForFunction(({ type, expected, offset }) =>
    window.diySyncReplay?.events().slice(offset).find((e) => e.type === type &&
      Object.entries(expected).every(([key, value]) => e[key] === value)),
  { type, expected, offset }, { timeout });
  const proof = await handle.jsonValue();
  await handle.dispose();
  assert(proof.changed_pixels > 0);
  assert.equal(proof.rendered_snapshot_id, proof.geometry_id);
  assert.match(proof.renderer, /SwiftShader/);
  return proof;
}

async function viewAttempts(page, geometry, eventType) {
  const attempts = [];
  for (const view of ["side", "bev"]) {
    const offset = (await events(page)).length;
    await page.locator(`[data-view=${view}]`).click();
    const handle = await page.waitForFunction(({ offset, view, id, eventType }) =>
      window.diySyncReplay.events().slice(offset).find((e) => e.geometry_id === id && e.view === view &&
        ["geometry_unproven", eventType].includes(e.type)),
    { offset, view, id: geometry.geometry_id, eventType }, { timeout: 75000 });
    const result = await handle.jsonValue();
    await handle.dispose();
    attempts.push(result);
    if (result.type === eventType) {
      assert(result.changed_pixels > 0);
      assert.equal(result.rendered_snapshot_id, result.geometry_id);
      return { ready: result, attempts };
    }
  }
  return { ready: null, attempts };
}

function measurements(clock, rows, renders) {
  const toHost = (value) => value === null || value === undefined ? null :
    (BigInt(clock.offset_ns) + BigInt(Math.round(value * 1e6))).toString();
  const by = (type) => new Map(rows.filter((row) => row.type === type).map((row) => [row.sequence, row]));
  const sent = by("sent"), received = by("received"), written = by("D_written"), dApply = by("D_apply");
  const byGeometry = new Map([...written.values()].filter((row) => row.snapshot)
    .map((row) => [row.snapshot.snapshot_id, row]));
  const unique = new Map();
  for (const event of renders) if (event.type === "view_drawn" && !unique.has(event.geometry_id)) {
    unique.set(event.geometry_id, event);
  }
  const perSnapshot = [];
  for (const render of unique.values()) {
    const { sequence } = byGeometry.get(render.geometry_id);
    const transport = received.get(sequence).monotonic_ns;
    const publish = written.get(sequence).monotonic_ns;
    const capture = sent.get(sequence).monotonic_ns;
    const paint = toHost(render.elapsed_ms);
    const http = toHost(render.stages?.http_parsed_ms);
    const beginning = toHost(render.stages?.static_init_started_ms);
    const staticReady = toHost(render.stages?.static_decoded_ms);
    const renderer = toHost(render.stages?.renderer_started_ms);
    const prepared = toHost(render.stages?.frame_prepared_ms);
    perSnapshot.push({
      sequence, geometry_id: render.geometry_id, cutoff_ns: render.geometry_cutoff_ns,
      frame_id: render.frame_id, changed_pixels: render.changed_pixels, dimensions: [render.width, render.height],
      d_queue_ms: ms(dApply.get(sequence).monotonic_ns, transport),
      sent_to_received_ms: ms(transport, capture), received_to_written_ms: ms(publish, transport),
      written_to_http_ms: http ? ms(http, publish) : null,
      http_to_renderer_start_ms: http && renderer ? ms(renderer, http) : null,
      renderer_start_to_asset_ms: renderer && beginning ? ms(beginning, renderer) : null,
      static_request_decode_ms: beginning && staticReady ? ms(staticReady, beginning) : null,
      decode_to_prepared_ms: staticReady && prepared ? ms(prepared, staticReady) : null,
      prepared_to_paint_ms: prepared ? ms(paint, prepared) : null,
      written_to_paint_ms: ms(paint, publish),
      received_to_paint_ms: ms(paint, transport), sent_to_paint_ms: ms(paint, capture),
    });
  }
  const samples = [...sent.keys()].map((seq) => ms(received.get(seq).monotonic_ns, sent.get(seq).monotonic_ns))
    .sort((a, b) => a - b);
  const pct = (fraction) => samples[Math.ceil(samples.length * fraction) - 1];
  return { sample_count: samples.length, recorded_frames: [...sent.values()].reduce((n, x) => n + x.frames.length, 0),
    source_span_ms: ms([...sent.values()].at(-1).scheduled_ns, sent.get(0).scheduled_ns),
    actual_send_span_ms: ms([...sent.values()].at(-1).monotonic_ns, sent.get(0).monotonic_ns),
    link_median_ms: pct(.5), link_p95_ms: pct(.95), d_peak_rss_kib: rows.at(-1).peak_rss_kib, perSnapshot };
}

async function main() {
  await mkdir(root, { recursive: false });
  const server = await start("server", ["-m", "cfsd.viewer.serve", "--port", "0", "--offline",
    "--a-package", process.env.DIY_R5_A_PACKAGE, "--live-export", live,
    "--final-cutoff-ns", process.env.DIY_R5_FINAL, "--link-delay-ms", String(delay)], true);
  let browser, feed, page;
  try {
    const origin = await new Promise((resolve, reject) => {
      let text = "";
      server.stdout.on("data", (chunk) => {
        text += chunk;
        const match = text.match(/Observer: (http:\/\/127\.0\.0\.1:\d+)\//);
        if (match) resolve(match[1]);
      });
      const timeout = setTimeout(() => reject(new Error("E server did not bind")), 10000);
      timeout.unref();
      server.once("exit", (code) => reject(new Error(`E server exited ${code}`)));
      server.once("error", reject);
    });
    browser = await chromium.launch({
      executablePath: process.env.DIY_CHROMIUM || "/usr/bin/chromium", headless: true,
      args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
        "--disable-accelerated-video-decode"],
    });
    const context = await browser.newContext({ viewport: { width: 800, height: 560 } });
    const external = [], errors = [];
    await context.route("**/*", async (route) => {
      const url = new URL(route.request().url());
      if (["http:", "https:"].includes(url.protocol) && url.origin !== origin) {
        external.push(url.href);
        return route.abort();
      }
      return route.continue();
    });
    page = await context.newPage();
    page.setDefaultTimeout(75000);
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto(`${origin}/sync?live=1&dpr=.55&quiet=${Number(quiet)}&renderer=${process.env.DIY_RENDERER || "bundle"}`);
    await page.getByText("等待 D 发布首块").waitFor();
    assert.equal(await page.locator("iframe.active").count(), 0);
    assert.match(await page.locator("#link-delay").textContent(), new RegExp(` ${delay} ms`));
    const clock = await calibrate(page);
    feed = await start("feed", ["-m", "cfsd.viewer.tests.round5_feed", process.env.DIY_R5_PACKETS,
      live, trace, "--delay-ms", String(delay), "--voxel", process.env.DIY_R5_VOXEL || ".12",
      "--samples", process.env.DIY_R5_SAMPLES || "400000", "--points", process.env.DIY_R5_POINTS || "150000"]);
    const finished = ended(feed);
    // Save the error as data until the browser checks or the producer finishes.
    const producer = finished.then(() => null, (error) => error);
    const first = await Promise.race([drawn(page, "geometry_first_paint"), producer.then((error) =>
      error ? Promise.reject(error) : new Promise(() => {}))]);
    let pausedWhileReceiving = null;
    if (process.env.DIY_R5_HOLD_DURING_FEED === "1") {
      await page.locator("#live-mode").click();
      const held = await current(page);
      const status = () => page.evaluate(() => window.diySyncReplay.liveStatus());
      const before = await status();
      assert(!before.realtime);
      await page.waitForFunction((sequence) => window.diySyncReplay.liveStatus().sequence > sequence, before.sequence);
      assert.deepEqual(await current(page), held);
      pausedWhileReceiving = { held, before, after: await status() };
      await page.locator("#live-mode").click();
    }
    const error = await producer;
    if (error) throw error;
    const final = await drawn(page, "view_drawn", { geometry_cutoff_ns: process.env.DIY_R5_FINAL, view: "follow" },
      0, Number(process.env.DIY_R5_FINAL_TIMEOUT_MS || 75000));
    assert.equal((await current(page)).geometry_id, final.geometry_id);
    if (process.env.DIY_RENDERER) assert.equal(final.render_path, process.env.DIY_RENDERER);
    const samples = (await readFile(trace, "utf8")).trim().split("\n").map(JSON.parse);
    const base = { delay, quiet, clock, first, final, paused_while_receiving: pausedWhileReceiving,
      ...measurements(clock, samples, await events(page)) };
    await writeFile(join(root, "timing.json"), JSON.stringify(base, null, 2) + "\n");
    if (process.env.DIY_R5_MEASURE_ONLY === "1") {
      assert.deepEqual(external, []);
      assert.deepEqual(errors, []);
      await writeFile(join(root, "result.json"), JSON.stringify({ ...base, end_clock: await calibrate(page),
        events: await events(page) }, null, 2) + "\n");
      return;
    }
    const { ready, attempts } = await viewAttempts(page, final, "final_snapshot_interaction_ready");
    await page.locator("#live-mode").click();
    const historical = await page.evaluate((id) => fetch("/live.json").then((r) => r.json())
      .then((doc) => doc.scene.sensor_replay.ticks.findIndex((tick) => tick.geometry_id === id)), first.geometry_id);
    assert(historical >= 0);
    await page.locator("[data-view=follow]").click();
    const beforeHistory = (await events(page)).length;
    await page.locator("#timeline").evaluate((slider, index) => {
      slider.value = index;
      slider.dispatchEvent(new Event("input", { bubbles: true }));
    }, historical);
    await drawn(page, "view_drawn", { geometry_id: first.geometry_id, view: "follow" }, beforeHistory);
    const held = await current(page);
    const history = await viewAttempts(page, held, "view_switch_drawn");
    if (history.ready) {
      assert.equal(history.ready.frame_id, held.frame_id);
      assert.equal(history.ready.cutoff_ns, held.cutoff_ns);
    }
    let resumed = null;
    if (process.env.DIY_R5_RESUME === "1") {
      const offset = (await events(page)).length;
      await page.locator("[data-view=follow]").click();
      await drawn(page, "view_drawn", { geometry_id: first.geometry_id, view: "follow" }, offset);
      const resumeOffset = (await events(page)).length;
      await page.locator("#live-mode").click();
      resumed = await drawn(page, "view_drawn", { geometry_id: final.geometry_id, frame_id: final.frame_id,
        view: "follow" }, resumeOffset);
    }
    const historyWallMs = history.ready ? history.ready.elapsed_ms - history.ready.view_input_elapsed_ms : null;
    const viewState = await page.evaluate(() => window.diySyncReplay.liveStatus());
    assert(viewState.renderer_cache <= 2);
    assert.deepEqual(external, []);
    assert.deepEqual(errors, []);
    const renderEvents = await events(page);
    const summary = { ...base,
      end_clock: await calibrate(page), historical_input_to_pixel_ms: historyWallMs,
      ready, final_switch_attempts: attempts, historical_switch: history, resumed, cache: viewState };
    await writeFile(join(root, "result.json"), JSON.stringify({ ...summary, events: renderEvents }, null, 2) + "\n");
    console.log(JSON.stringify({ ...summary, first: first.elapsed_ms, final: final.elapsed_ms, ready: ready?.elapsed_ms }));
  } catch (error) {
    if (page) await writeFile(join(root, "failed.json"),
      JSON.stringify({ error: error.message, events: await events(page).catch(() => []) }, null, 2));
    throw error;
  } finally {
    await browser?.close();
    server.kill("SIGTERM");
    if (feed && feed.exitCode === null) feed.kill("SIGTERM");
  }
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
