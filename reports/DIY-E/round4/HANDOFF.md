# DIY-P0-E-004 · 实时首块交接

E 在 D 目录尚未存在时即可启动。D 通过第四轮 `latest` 指针发布首块后，同一页面自动显示已到达的原片与几何，并留下可核对的绘制事件。首批使用同一条程序合成路线。

- D 首包发布为 `5fa74a304acedd5af5ceb2c9d0309c741d079e75`，首条前向 RGB-D 发布 1,690 个静态点。首块 SPZ SHA-256 为 `661bee10cd9c821f256fa8fe09f4b2637a5ff50a729c7e1fede3534a8254a608`。
- B 完整回放索引来自 `042d50156d5b685d25966286765bb8a2873ae8ba`，原始采集清单 SHA-256 为 `1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad`。规范化命令和 A 锁定离线包准备见 [第三轮交接](../round3/HANDOFF.md)。

先在 E 根目录启动。设置 `R` 为自己的 B/A 私有数据目录，`W` 为本次新目录，两个终端共享同样的路径。

```bash
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=
export R=/workspace/scratch/diy-e-r2
export W=/workspace/scratch/diy-e-r4/first-replay
python3 -B -m cfsd.viewer.serve --offline --port 18840 \
  --live-export "$W" --b-capture "$R/full-admitted" --a-package "$R/a-demo" \
  --final-cutoff-ns 1799999999000000123
```

打开 `http://127.0.0.1:18840/sync?live=1&dpr=.35`，看到首块等待。另一个终端进入 D 固定提交的检出根目录，按下列命令发布。

```bash
python3 -B -m cfsd.geometry.session "$W" reports/DIY-D/round4/first-packet/packet.json
sha256sum "$W/web/s00000/static.spz"
```

A 可用 `window.diySyncReplay.events()` 读取 `snapshot_received`、`geometry_first_paint`、`view_drawn`、`view_switch_drawn`、`final_snapshot_interaction_ready`。同名 DOM 事件有 `diy:` 前缀。首绘要求 iframe 的 D 快照 ID 与目标一致、时间轴选择的帧一致，并在 Spark 开关对照中读到可见 RGB 差异。最后一个事件要求显式声明的最终截止已绘出且同一快照完成实际视角变更，本首包示例可点击侧视触发。切换后读取 `local_pose`、`rendered_snapshot_id`、`received_elapsed_ms` 和 `elapsed_ms`；同页计时在同一个浏览器单调钟域上。

`window.diySyncReplay.inspect()` 读当前确认画面，`liveStatus()` 读实时状态、最新截止、缓存量与丢弃数。实时暂停后仍接收上游更新，手动恢复后追到最新。第三轮 `/sync` 无查询参数的离线回放入口仍可用。

## 整段接口与 A 录屏

D 第四轮会话可直接把生成目录交给 `--live-export`。省略 `--b-capture` 时，E 只读取 D 已提交版本中的原片清单。使用完整缓存、浏览器新开或读取完成态时，给 `--final-cutoff-ns` 传实际末块截止。收到末块并实际切视角后发 `final_snapshot_interaction_ready`；当该条件、全部原片解码及全部几何像素验证同时满足时才发 `sequence_interaction_ready`。单独点击中间快照的视角会发 `view_switch_drawn`。

A 联调使用 `1ce384c3cbfc5179bbb053736fd99b7524f96c5c` 的 `cfsd.repro.demo` 与 `cfsd.repro.e2e_video`。在通过的 A 缓存上运行以下命令，可录制同步原片、跟随、侧视、暂停与回到首帧。Redwood 产物只写私有输出。

```bash
python3 -B -m cfsd.repro.e2e_video --matrix "$V/a-demo-live" \
  --case redwood-01 --mode sync --out "$V/a-video"
```

E 自动化也可用 `DIY_R4_URL=http://127.0.0.1:18844 DIY_R4_CASE=ready DIY_R4_OUT="$V/check" node cfsd/viewer/tests/round4.cjs`，保存浏览器事件和最终验收。命令、SHA 和回归条件见 [第四轮结果](RESULT.md)。
