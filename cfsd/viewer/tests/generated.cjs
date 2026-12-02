const assert = require("node:assert/strict");
const { writeFile } = require("node:fs/promises");
const { chromium } = require("playwright");

const origin = new URL(process.env.DIY_GENERATED_URL);
const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const state = (page) => page.evaluate(() => window.diySyncReplay.inspect().current);
const seen = (page) => page.evaluate(() => window.diySyncReplay.events());

async function event(page, type, fields = {}, offset = 0) {
  const handle = await page.waitForFunction(({ type, fields, offset }) =>
    window.diySyncReplay?.events().slice(offset).find((entry) => entry.type === type &&
      Object.entries(fields).every(([key, value]) => entry[key] === value)), { type, fields, offset });
  return handle.jsonValue();
}

async function jump(page, index, cutoff) {
  await page.locator("#timeline").evaluate((input, target) => {
    input.value = String(target);
    input.dispatchEvent(new Event("input", { bubbles: true }));
  }, index);
  await page.waitForFunction((t) => window.diySyncReplay.inspect().current?.cutoff_ns === t, cutoff);
}

async function main() {
  const browser = await chromium.launch({
    executablePath: process.env.DIY_CHROMIUM || "/usr/bin/chromium", headless: true,
    args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
  });
  const context = await browser.newContext({ viewport: { width: 1120, height: 785 } });
  const page = await context.newPage();
  page.setDefaultTimeout(60000);
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  let blocked = null;
  await context.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    assert.equal(url.origin, origin.origin);
    if (blocked === url.pathname) await delay(2200);
    await route.continue().catch((error) => { if (blocked !== url.pathname) throw error; });
  });
  try {
    const query = new URLSearchParams({ live: "1", dpr: ".35", generated_timeout_ms: "1000" });
    if (process.env.DIY_RENDERER) query.set("renderer", process.env.DIY_RENDERER);
    await page.goto(new URL("/sync?" + query, origin).href);
    await event(page, "geometry_first_paint");
    await page.locator("#live-mode").click();
    const catalog = await page.evaluate(async () => (await (await fetch("/live.json")).json()).scene);
    assert.equal(catalog.generated_views.length, 4);
    const row = catalog.generated_views.find((x) => x.model.name === "streetnvs");
    const replay = catalog.sensor_replay;
    const id = replay.ticks.findIndex((tick) => tick.cutoff_ns === row.target_time_ns);
    assert(id >= 0);
    await jump(page, id, row.target_time_ns);
    await page.locator("[data-view=side]").click();
    await page.waitForFunction(() => window.diySyncReplay.inspect().current?.view === "side");
    assert((await state(page)).geometry_active);
    const held = await state(page);
    const select = page.locator("#generated-model");
    const got = [];
    for (const model of ["streetnvs", "anyview-dvs"]) {
      await select.selectOption(model);
      got.push(await event(page, "generated_comparison_drawn", { model, model_mode: "protocol_mock" }));
      assert.equal(await page.locator("#generated-views img").count(), 4);
      assert(await page.locator("#generated-views img").evaluateAll((imgs) => imgs.every((img) =>
        img.complete && img.naturalWidth && img.naturalHeight)));
      assert.match(await page.locator("#generated-status").textContent(), /协议模拟/);
      assert.deepEqual(await state(page), held);
    }
    if (process.env.DIY_GENERATED_PNG) {
      await page.locator("#generated-review").screenshot({ path: process.env.DIY_GENERATED_PNG });
    }
    await select.selectOption("off");
    assert(await page.locator("#generated-views").isHidden());
    blocked = row.assets.generated.url;
    const offset = (await seen(page)).length;
    await select.selectOption("streetnvs");
    const timeout = await event(page, "generated_fallback", { reason: "timeout" }, offset);
    assert(await page.locator("#generated-views").isHidden());
    await delay(2300);
    blocked = null;
    assert(await page.locator("#generated-views").isHidden());
    assert.deepEqual(await state(page), held);
    await jump(page, id + 1, replay.ticks[id + 1].cutoff_ns);
    const stale = await event(page, "generated_fallback", { reason: "stale" }, offset);
    assert(await page.locator("#generated-views").isHidden());
    assert.deepEqual(errors, []);
    assert((await state(page)).geometry_active);
    const result = { models: got, timeout, stale, diyStillActive: true, errors };
    if (process.env.DIY_GENERATED_OUT) {
      await writeFile(process.env.DIY_GENERATED_OUT, JSON.stringify(result, null, 2) + "\n");
    }
    console.log(JSON.stringify(result));
  } catch (error) {
    const diagnostic = { error: error.message, pageErrors: errors, current: await state(page).catch(() => null),
      status: await page.locator("#generated-status").textContent().catch(() => null),
      events: (await seen(page).catch(() => [])).slice(-15) };
    console.error(JSON.stringify(diagnostic));
    throw error;
  } finally {
    await browser.close();
  }
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
