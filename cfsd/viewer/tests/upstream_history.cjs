const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const { writeFile } = require("node:fs/promises");
const { chromium } = require("playwright");

const origin = new URL(process.env.DIY_ORIGINAL_URL);

async function check(browser, dataset) {
  const page = await browser.newPage({ viewport: { width: 800, height: 560 } });
  page.setDefaultTimeout(55000);
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.route("**/*", (route) => {
    const url = new URL(route.request().url());
    return url.protocol.startsWith("http") && url.origin !== origin.origin ? route.abort() : route.continue();
  });
  const seeks = [];
  try {
    await page.goto(new URL(`/viewer3d.html?d=${dataset}&dpr=.25&car=0&traffic=0&play=0`, origin).href);
    const timeline = await page.evaluate(async (dataset) => (await (await fetch(`/${dataset}/timeline.json`)).json()), dataset);
    await page.waitForFunction((points) => window.__fsd?.ready && window.__fsd.nStatic === points, timeline.n_static);
    for (const position of [0, timeline.frames.length - 1, Math.floor(timeline.frames.length / 2), 0]) {
      const frame = timeline.frames[position];
      const started = await page.locator("#tl").evaluate((slider, t) => {
        const now = performance.now();
        slider.value = t;
        slider.dispatchEvent(new Event("input", { bubbles: true }));
        return now;
      }, frame.t - timeline.frames[0].t);
      await page.waitForFunction((suffix) => {
        const image = document.getElementById("frontImg");
        return image.src.endsWith(suffix) && image.complete && image.naturalWidth > 0;
      }, frame.front);
      const elapsed_ms = (await page.evaluate(() => performance.now())) - started;
      const canvas = await page.locator("canvas").first().screenshot();
      const canvas_sha256 = createHash("sha256").update(canvas).digest("hex");
      seeks.push({ position, front: frame.front, elapsed_ms, canvas_sha256 });
    }
    assert.notEqual(seeks[0].canvas_sha256, seeks[1].canvas_sha256);
    assert.deepEqual(errors, []);
    return { dataset, splats: timeline.n_static, seeks, errors };
  } catch (error) {
    return { dataset, seeks, errors, error: error.message };
  } finally {
    await page.close();
  }
}

async function main() {
  const browser = await chromium.launch({ executablePath: process.env.DIY_CHROMIUM || "/usr/bin/chromium",
    headless: true, args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });
  try {
    const results = [];
    for (const name of ["synth-lite", "synth"]) results.push(await check(browser, name));
    const evidence = JSON.stringify(results, null, 2) + "\n";
    if (process.env.DIY_ORIGINAL_OUT) await writeFile(process.env.DIY_ORIGINAL_OUT, evidence);
    console.log(evidence);
    if (results.some((result) => result.error)) process.exitCode = 1;
  } finally {
    await browser.close();
  }
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
