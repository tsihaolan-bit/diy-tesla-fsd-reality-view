import test from "node:test";
import assert from "node:assert/strict";
import { ageMs, observationDraft, SnapshotState } from "../static/state.mjs";

class Clock {
  time = 0;
  queue = [];
  now = () => this.time;
  set = (fn, delay) => {
    const record = { fn, at: this.time + delay };
    this.queue.push(record);
    return record;
  };
  clear = (record) => {
    this.queue = this.queue.filter((item) => item !== record);
  };
  async advance(ms) {
    const end = this.time + ms;
    while (true) {
      this.queue.sort((a, b) => a.at - b.at);
      const record = this.queue[0];
      if (!record || record.at > end) break;
      this.queue.shift();
      this.time = record.at;
      record.fn();
      for (let i = 0; i < 6; i++) await Promise.resolve();
    }
    this.time = end;
  }
}

const snapshot = (index) => ({ snapshot_id: `s${index}` });
const config = { delay: 10, jitter: 0, loss: 0, timeout: 120, seed: 37 };

function setup() {
  const clock = new Clock();
  const activations = [];
  const loads = [];
  const invalid = new Set();
  const wait = new Map();
  const state = new SnapshotState({ clock, prepare: async (snap) => {
    const { snapshot_id: id } = snap;
    loads.push(id);
    if (wait.has(id)) await new Promise((resolve) => clock.set(resolve, wait.get(id)));
    if (id === "broken") throw new Error("bad SPZ");
    return { valid: () => !invalid.has(id), activate: () => activations.push(id) };
  } });
  state.setProfile(config);
  const select = (index) => state.select(snapshot(index), index);
  const show = async (index) => {
    const task = select(index);
    await clock.advance(11);
    await task;
  };
  return { state, clock, activations, loads, invalid, wait, select, show };
}

test("precision and clock mapping stay independent of receipt and completion clocks", () => {
  const mark = { ns: "1799999999123456789", clock_domain: "camera_ns" };
  assert.equal(ageMs(mark, {}, 0, "1799999999124456790"), null);
  assert.equal(ageMs({ ...mark, clock_domain: "unix_epoch_ns" }, {}, 0, "1799999999124456790"), 1.000001);
  const anchor = { clock_domain: "camera_ns", ns: "1799999999124456790" };
  assert.equal(ageMs(mark, { clock_anchor: anchor }, 2, "0"), 3.000001);
  const map = { clock_domain: "camera_ns", anchor_ns: mark.ns, unix_epoch_ns: "123456789" };
  assert.equal(ageMs(mark, { clock_mapping: map }, 0, "124456790"), 1.000001);
  assert.equal(ageMs(mark, { clock_mapping: map }, 0, "12445678"), null);
});

test("empty cache remains empty offline, reconnect can confirm", async () => {
  const { state, clock, loads, select } = setup();
  state.setOnline(false);
  await select(2);
  assert.equal(state.current, null);
  assert.equal(state.confirmed, null);
  assert.match(state.error, /没有可用缓存/);
  assert.deepEqual(loads, []);
  state.setOnline(true);
  const task = select(2);
  await clock.advance(11);
  await task;
  assert.equal(state.current.snapshot.snapshot_id, "s2");
  assert.equal(state.roundtrip, 10);
});

test("disconnection preserves the screen, invalid cache is never shown and cached history is labeled", async () => {
  const { state, select, show, activations, invalid } = setup();
  await show(1);
  await show(2);
  state.setOnline(false);
  await select(3);
  assert.equal(state.current.index, 2);
  await select(1);
  assert.equal(state.current.index, 1);
  assert.equal(state.confirmed.index, 2);
  invalid.add("s2");
  await select(2);
  assert.equal(state.current.index, 1);
  assert.deepEqual(activations, ["s1", "s2", "s1"]);
});

test("duplicate requests merge and completed stale preparations cannot activate", async () => {
  const { state, clock, show, select, loads, activations, wait } = setup();
  await show(0);
  wait.set("s1", 50);
  const first = select(1);
  await select(1);
  await clock.advance(12);
  const second = select(2);
  assert.equal(state.current.index, 0);
  await clock.advance(50);
  await Promise.all([first, second]);
  assert.equal(state.current.index, 2);
  assert.equal(state.confirmed.index, 2);
  assert.equal(state.cache.has("s1"), false);
  assert.equal(state.discarded, 1);
  assert.deepEqual(activations, ["s0", "s2"]);
  assert.deepEqual(loads, ["s0", "s1", "s2"]);
});

test("a response that finishes after disconnect and reconnect is still stale", async () => {
  const { state, clock, show, select, wait } = setup();
  await show(0);
  wait.set("s1", 50);
  const late = select(1);
  await clock.advance(12);
  state.setOnline(false);
  state.setOnline(true);
  await clock.advance(50);
  await late;
  assert.equal(state.current.index, 0);
  assert.equal(state.confirmed.index, 0);
  assert.equal(state.discarded, 1);
});

test("timeout, loss and decoder failure keep the confirmed snapshot", async () => {
  const { state, clock, show, select } = setup();
  await show(0);
  state.setProfile({ ...config, delay: 100, timeout: 25 });
  const late = select(1);
  await clock.advance(26);
  await late;
  assert.equal(state.status, "timeout");
  state.setProfile({ ...config, loss: 100, timeout: 25 });
  const lost = select(2);
  await clock.advance(26);
  await lost;
  assert.equal(state.status, "loss");
  state.setProfile(config);
  const broken = state.select({ snapshot_id: "broken" }, 3);
  await clock.advance(11);
  await broken;
  assert.equal(state.status, "failed");
  assert.equal(state.current.index, 0);
  assert.equal(state.confirmed.index, 0);
});

test("pausing invalidates the in-flight frame and freezes the displayed time", async () => {
  const { state, clock, show, select } = setup();
  await show(0);
  const pending = select(1);
  state.pausePending();
  await clock.advance(11);
  await pending;
  assert.equal(state.current.index, 0);
  assert.equal(state.desired.index, 0);
  assert.equal(state.status, "ready");
});

test("draft uses the rendered snapshot and expires in thirty seconds", () => {
  const demo = { scene_id: "sample", map_frame: "local" };
  const snap = { ...snapshot(2), source_frames: [{ frame_id: "a" }, { frame_id: "b" }] };
  assert.equal(observationDraft({ ...demo, map_frame: null }, snap, "top"), null);
  const result = observationDraft(demo, snap, "top", 9_000);
  assert.equal(result.snapshot_id, "s2");
  assert.equal(result.view, "top");
  assert.deepEqual(result.source_frames, ["a", "b"]);
  assert.equal(Date.parse(result.expires_at) - Date.parse(result.created_at), 30_000);
  assert.deepEqual(result.constraints, { local_only: true, historical_observation: true });
});

test("media PTS selects the held mask and supports backwards seeking", async () => {
  const { maskFrameAt } = await import("../static/state.mjs");
  const masks = ["0", "250000000", "510000001"].map((presentation_time_ns, frame_index) =>
    ({ presentation_time_ns, frame_index }));
  assert.equal(maskFrameAt(masks, .249).frame_index, 0);
  assert.equal(maskFrameAt(masks, .510).frame_index, 2);
  assert.equal(maskFrameAt(masks, .26).frame_index, 1);
  assert.equal(maskFrameAt(masks, NaN), null);
});
