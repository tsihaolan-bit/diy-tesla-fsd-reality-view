// The seeded mock transport and snapshot acceptance guards follow the previous NVS-E observer.
export const PROFILES = {
  normal: { delay: 80, jitter: 0, loss: 0, timeout: 20000, seed: 37 },
  weak: { delay: 780, jitter: 300, loss: 20, timeout: 15000, seed: 37 },
  reorder: { delay: 120, jitter: 0, loss: 0, timeout: 15000, reorder: 1200, seed: 37 },
  timeout: { delay: 1100, jitter: 0, loss: 0, timeout: 450, seed: 37 },
};

const realClock = {
  now: () => performance.now(),
  set: (fn, delay) => setTimeout(fn, delay),
  clear: (handle) => clearTimeout(handle),
};
const fault = (code, message) => Object.assign(new Error(message), { code });

class MockLink {
  constructor(clock) {
    this.clock = clock;
    this.online = true;
    this.configure(PROFILES.normal);
  }

  configure(profile) {
    this.profile = profile;
    this.randomSeed = profile.seed;
    this.sequence = 0;
  }

  random() {
    this.randomSeed = (Math.imul(this.randomSeed, 1664525) + 1013904223) >>> 0;
    return this.randomSeed / 4294967296;
  }

  run(work) {
    if (!this.online) return Promise.reject(fault("offline", "模拟断开"));
    const { delay, jitter, loss, timeout, reorder } = this.profile;
    const dropped = this.random() * 100 < loss;
    const offset = (this.random() * 2 - 1) * jitter;
    const queued = reorder && this.sequence++ % 2 === 0 ? reorder : 0;
    const deadline = this.clock.now() + timeout;
    return new Promise((resolve, reject) => {
      let delivery;
      const timer = this.clock.set(() => {
        this.clock.clear(delivery);
        reject(fault(dropped ? "loss" : "timeout", dropped ? "模拟丢包" : "等待超时"));
      }, timeout);
      if (dropped) return;
      delivery = this.clock.set(async () => {
        try {
          if (this.clock.now() >= deadline) throw fault("timeout", "等待超时");
          const prepared = await work();
          if (this.clock.now() >= deadline) throw fault("timeout", "等待超时");
          resolve(prepared);
        } catch (error) {
          reject(error);
        } finally {
          this.clock.clear(timer);
        }
      }, Math.max(0, delay + offset + queued));
    });
  }
}

export function ageMs(observed, scene, elapsedMs, unixNowNs) {
  if (!observed) return null;
  const timestamp = BigInt(observed.ns);
  let difference;
  if (scene.clock_anchor?.clock_domain === observed.clock_domain) {
    difference = BigInt(scene.clock_anchor.ns) + BigInt(Math.floor(elapsedMs * 1e6)) - timestamp;
  } else if (observed.clock_domain === "unix_epoch_ns") {
    difference = BigInt(unixNowNs) - timestamp;
  } else if (scene.clock_mapping?.clock_domain === observed.clock_domain) {
    const map = scene.clock_mapping;
    difference = BigInt(unixNowNs) - BigInt(map.unix_epoch_ns) - (timestamp - BigInt(map.anchor_ns));
  } else {
    return null;
  }
  return difference < 0n ? null : Number(difference) / 1e6;
}

export class SnapshotState {
  constructor({ prepare, changed = () => {}, clock = realClock }) {
    this.prepare = prepare;
    this.changed = changed;
    this.clock = clock;
    this.link = new MockLink(clock);
    this.cache = new Map();
    this.events = [];
    this.current = null;
    this.confirmed = null;
    this.ticket = null;
    this.desired = null;
    this.status = "idle";
    this.roundtrip = null;
    this.error = null;
    this.discarded = 0;
  }

  log(message) {
    this.events.unshift(message);
    this.events.splice(8);
    this.changed();
  }

  setProfile(profile) {
    this.link.configure(profile);
  }

  setOnline(online) {
    if (this.link.online === online) return;
    this.link.online = online;
    this.ticket = null;
    this.status = online ? (this.current ? "ready" : "idle") : "offline";
    this.error = null;
    this.log(online ? "模拟链路已恢复" : "模拟断连 · 保留已确认画面");
  }

  clear() {
    this.ticket = null;
    this.desired = null;
    this.current = null;
    this.confirmed = null;
    this.status = this.link.online ? "idle" : "offline";
    this.error = null;
    this.roundtrip = null;
    this.events = [];
    this.cache.clear();
    this.changed();
  }

  pausePending() {
    if (!this.ticket) return;
    this.ticket = null;
    this.desired = this.current;
    this.status = this.current ? "ready" : "idle";
    this.log("已暂停等待中的帧");
  }

  commit(snapshot, index, prepared) {
    prepared.activate();
    this.current = { snapshot, index, prepared };
    if (!this.confirmed || index >= this.confirmed.index) this.confirmed = { snapshot, index };
    this.status = "ready";
    this.error = null;
  }

  async select(snapshot, index) {
    const key = snapshot.snapshot_id;
    if (this.ticket?.key === key) {
      this.log("同一快照请求已合并");
      return;
    }
    this.ticket = null;
    this.desired = { snapshot, index };
    const cached = this.cache.get(key);
    if (cached?.valid()) {
      this.commit(snapshot, index, cached);
      this.cache.delete(key);
      this.cache.set(key, cached);
      this.log("已使用缓存快照");
      return;
    }
    if (!this.link.online) {
      this.status = "offline";
      this.error = "该快照没有可用缓存";
      this.log(this.error);
      return;
    }

    const ticket = { key, started: this.clock.now() };
    const isCurrent = () => this.ticket === ticket && this.link.online;
    this.ticket = ticket;
    this.status = "pending";
    this.error = null;
    this.log(`等待快照 ${key}`);
    try {
      const prepared = await this.link.run(() => {
        if (!isCurrent()) throw fault("stale", "快照请求已过期");
        return this.prepare(snapshot, isCurrent);
      });
      if (!isCurrent()) {
        this.discarded++;
        this.log("已丢弃迟到的旧快照");
        return;
      }
      this.commit(snapshot, index, prepared);
      this.cache.set(key, prepared);
      if (this.cache.size > 12) this.cache.delete(this.cache.keys().next().value);
      this.roundtrip = this.clock.now() - ticket.started;
      this.log(`已确认 ${key}`);
    } catch (error) {
      if (!isCurrent()) {
        this.discarded++;
        this.log("已丢弃过期请求");
        return;
      }
      this.roundtrip = this.clock.now() - ticket.started;
      this.status = error.code === "timeout" || error.code === "loss" ? error.code : "failed";
      this.error = error.message;
      this.log(`快照失败 · ${error.message}`);
    } finally {
      if (this.ticket === ticket) this.ticket = null;
    }
  }
}

export function observationDraft(scene, snapshot, camera, nowMs = Date.now()) {
  if (!scene.map_frame || !snapshot) return null;
  return {
    intent: "observe_locally", scene_id: scene.scene_id, map_frame: scene.map_frame,
    snapshot_id: snapshot.snapshot_id, view: camera, source_frames: snapshot.source_frames.map((f) => f.frame_id),
    created_at: new Date(nowMs).toISOString(), expires_at: new Date(nowMs + 30_000).toISOString(),
    constraints: { local_only: true, historical_observation: true },
  };
}
