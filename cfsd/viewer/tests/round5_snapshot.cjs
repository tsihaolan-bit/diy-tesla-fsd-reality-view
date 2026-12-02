const assert = require("node:assert/strict");
const { writeFile } = require("node:fs/promises");
const { chromium } = require("playwright");

const origin = new URL(process.env.DIY_R5_URL);
const cases = (process.env.DIY_R5_SNAPSHOT_SET || "last").split(",");
const modes = (process.env.DIY_R5_SNAPSHOT_MODES || "0,1").split(",");
const out = process.env.DIY_R5_OUT;
const requestedDpr = process.env.DIY_R5_DPR || ".55";

async function main() {
  const browser = await chromium.launch({ executablePath: process.env.DIY_CHROMIUM || "/usr/bin/chromium",
    headless: true, args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
      "--disable-accelerated-video-decode"] });
  const results = [];
  try {
    const response = await fetch(new URL("/library.json", origin));
    assert(response.ok);
    const { scenes: [scene] } = await response.json();
    const named = { first: scene.snapshots[0], middle: scene.snapshots[Math.floor(scene.snapshots.length / 2)],
      last: scene.snapshots.at(-1) };
    for (const name of cases) for (const quiet of modes) {
      const geometry = named[name];
      assert(geometry);
      const cursor = scene.sensor_replay.ticks.findIndex((tick) => tick.geometry_id === geometry.snapshot_id &&
        tick.originals[scene.sensor_replay.primary_camera_id]);
      assert(cursor >= 0, "The snapshot must have its verified original");
      const context = await browser.newContext({ viewport: { width: 800, height: 560 } });
      const page = await context.newPage();
      const external = [];
      await context.route("**/*", async (route) => {
        const url = new URL(route.request().url());
        if (url.origin !== origin.origin) {
          external.push(url.href);
          return route.abort();
        }
        return route.continue();
      });
      try {
        const params = new URLSearchParams({ index: String(cursor), quiet, dpr: requestedDpr });
        await page.goto(new URL(`/sync?${params}`, origin).href);
        const handle = await page.waitForFunction(() => window.diySyncReplay?.events()
          .find((event) => event.type === "geometry_first_paint"), null, { timeout: 45000 });
        const proof = await handle.jsonValue();
        assert(proof.changed_pixels > 0);
        assert.match(proof.renderer, /SwiftShader/);
        assert.equal(proof.geometry_id, geometry.snapshot_id);
        assert.equal(proof.rendered_snapshot_id, geometry.snapshot_id);
        const current = await page.evaluate(() => window.diySyncReplay.inspect().current);
        assert.equal(current.frame_id, proof.frame_id);
        assert.equal(current.original_decoded, true);
        assert.deepEqual(external, []);
        results.push({ name, quiet, proof, current });
      } catch (error) {
        results.push({ name, quiet, error: error.message,
          events: await page.evaluate(() => window.diySyncReplay?.events()).catch(() => []) });
      } finally {
        if (out) await writeFile(out, JSON.stringify(results, null, 2) + "\n");
        await context.close();
      }
    }
    console.log(JSON.stringify(results.map((result) => ({ name: result.name, quiet: result.quiet,
      error: result.error, elapsed_ms: result.proof?.elapsed_ms, changed_pixels: result.proof?.changed_pixels }))));
    if (results.some(({ error }) => error)) process.exitCode = 1;
  } finally {
    await browser.close();
  }
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
