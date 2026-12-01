# DIY-P0-A-003 · Agent A 第三轮结果

已交付从只读 B 录包到 D 流式几何、E 同步回放和 H.264 操作视频的 CPU 入口。第二轮同一路线的 5 秒与 30 秒前缀各做三次，核对了 D 发布事件、E 首帧、实际切侧视和相机原片。正式 Isaac 实测待负责人提供获准录包。

- 正式任务 v3.0，任务提交 `190dfe913cfa5fee08eb9eed08fba2434f7e9597`，开发基线 `0b9196556cab374ee6a65f90cf6ac5b3db30b6c7`，成果分支 `exec/diy-a-repro`。 [任务单](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/190dfe913cfa5fee08eb9eed08fba2434f7e9597/tasks/TASK.md)
- Agent A，2026-12-01（Asia/Shanghai）。首个可复跑交接已先推送 `68eee0c1dcb81b5be76363ece162120b735ce5c3`。正式六样本使用 A 的干净提交 `e29d83eee97e3e5c6bf9acabc38bee8c0f2ad2c6`。最终交付 SHA 可用 `git rev-parse exec/diy-a-repro` 查看。 [首份交接](HANDOFF.md) · [本轮文件](evidence/files.txt)
- 仅写 A 专属目录。第一、二轮报告、原版和轻量入口均保持原样。 [第一轮](../RESULT.md) · [第二轮](../round2/RESULT.md)

## 1. 验收状态

| 验收项 | 状态 | 证据 |
| --- | --- | --- |
| 只读录包、显式 B/D/E SHA、私有新目录、索引与计时 JSON/CSV | PASS | 实测从 B 观测目录读入；ZIP 分段读取、越界与评测资源拒绝有本机回归。 [复跑命令](HANDOFF.md) · [单元测试](evidence/validation.log) |
| 5 秒和 30 秒前缀同路线、同参数、各三次 | PASS | 程序合成回归 6/6，三次 5 秒、三次 30 秒。 [逐次计时](evidence/timings-stream.csv) |
| 记录解包/同步、首块可用几何、整段融合、导出、Viewer 有效首帧、实际切视角 | PASS | 使用 D `first_chunk_ready` 与 E 帧缓冲事件。观测纳秒、浏览器 `performance.now` 和主机单调时钟分开留存。 [计时 JSON](evidence/benchmark-stream.json) |
| E 实际显示时钟和原片身份 | PASS | 六次均核对显示的相机 ID、曝光 ns、D 几何截止及 B 原片解码后 RGBA 的 SHA。 [六次 E 记录](evidence/benchmark-stream.json) |
| 单独 H.264 录制原片与重建、跟随转侧视、暂停回看 | PASS | 合成录制独立运行，跟随、侧视、播放、暂停和历史跳转均有浏览器状态与原片像素校验。 [操作视频](operation.mp4) · [录屏记录](evidence/video.json) |
| 保护范围、原入口和冻结底座 | PASS | A 任务目录增量提交，无合并。冻结底座检查 251 个文件、0 个问题。 [验证日志](evidence/validation.log) |
| 真实 Isaac 5/30 秒采集和端到端 | 未做 | B 已发布个人采集和 CPU 回归入口。B 第三轮最终报告确认真实录包尚未获准提供。无采集墙钟可计。 [B 第三轮结果](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/b256848ae462e9924ffaca8363f22aff8759d51a/reports/DIY-B/round3/RESULT.md) |
| 原版全量连续交互 | 已知 FAIL | 第二轮 1,407,714 静态点的历史跳转组合用例超时 220 秒。本轮采用 D 的观测几何与 E 原版渲染组合，保留原版/轻量入口。 [第二轮原始超时](../round2/evidence/browser-60-full-timeout.json) |

## 2. 实测口径和结果

私有 Codex Cloud Linux x86_64，Intel Xeon Platinum 8573C，5 个可见逻辑 CPU。Python 3.12.14、NumPy 2.3.5、Pillow 13.0.0、OpenCV Headless 4.13.0.92、Playwright 1.62.0、Chromium 156.0.8078.79。E 用 Chromium 软件 WebGL2（ANGLE SwiftShader），窗口 800×560，DPR 0.55，几何画布 198×123。程序开启全新输出和 Chromium 上下文，复用通过 SHA 核对的本地 JS。OS 页缓存保留。正式样本顺序执行，操作录屏另跑。

- 录制 `diy-b-turn-occlusion` v2.0，seed 42002。源文件清单 `SHA256SUMS` 的 SHA-256 为 `1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad`。未裁剪 `capture.json` 的 SHA-256 为 `946994f2b19c72543145f22648227f544e35116b1579005abac193338c6d861b`。两档起点 `1799999999000000123` ns。B 原片 64×40、每相机名义 10 Hz。D 只用有注册光轴深度的前向 RGB-D 与程序生成的车体位姿，E 仍持有全部原片索引。本次没有评测留出相机、USD、网格或答案输入建图。
- 传入的名义录制时长为 30 个源时间秒。5 秒前缀保留 100 次曝光（前 50、左 50），30 秒保留 593 次（前 293、左 300）。曝光跨度分别为 4.907 / 29.907 个源秒。采集墙钟字段为 `null`。视频时间是浏览器录屏墙钟，采集模拟时间通过画面中的曝光和几何截止单列。
- D 同样使用 0.12 m 体素和自身默认基于时间、转向与末帧的快照策略。D 事件 `fusion_ms` 是生产者逐次融合累加，导出时间是串行快照的导出、SPZ 读回校验和发布累加；另给 D 子进程整段墙钟与读入/反投影。首块从 D 子进程启动计，A 在 50 ms 轮询中观察到发布事件后记同机 `monotonic_ns`。E 导航到首帧、按下侧视到 E 报告可见像素变化均采用实际起止，重叠阶段分别记录。E 自身浏览器事件与采集时钟均保留原值。

| 样本 | 解包/原片暂存 | B 同步 | D 首块 | D 融合 | 导出校验 | E 导航→首帧 | 切侧视 | 离线→E 首帧 | 离线→侧视 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 05s-01（首次） | 91.106 | 705.536 | 454.867 | 449.093 | 401.254 | 4,967.435 | 616.508 | 9,835.608 | 10,540.401 |
| 05s-02 | 82.709 | 705.536 | 353.971 | 430.561 | 360.424 | 4,847.171 | 705.767 | 9,924.201 | 10,681.566 |
| 05s-03 | 84.910 | 772.383 | 352.724 | 452.537 | 320.632 | 4,480.379 | 828.532 | 9,119.246 | 9,985.177 |
| **5 秒中位数** | 84.910 | 705.536 | 353.971 | 449.093 | 360.424 | 4,847.171 | 705.767 | 9,835.608 | 10,540.401 |
| 30s-01（首次） | 474.485 | 3,392.941 | 403.406 | 4,579.392 | 1,457.502 | 4,342.393 | 658.099 | 19,760.442 | 20,500.400 |
| 30s-02 | 414.580 | 3,330.417 | 418.002 | 4,642.125 | 1,532.247 | 4,656.105 | 637.784 | 19,668.110 | 20,438.677 |
| 30s-03 | 401.107 | 3,284.219 | 403.865 | 4,510.245 | 1,566.479 | 4,635.071 | 688.329 | 19,764.204 | 20,608.064 |
| **30 秒中位数** | 414.580 | 3,330.417 | 403.865 | 4,579.392 | 1,532.247 | 4,635.071 | 658.099 | 19,760.442 | 20,500.400 |

| 前缀 | B 曝光（前/左） | D 有效前向 | D 首块/最终静态点 | D 快照 | 前缀 SHA-256 |
| --- | ---: | ---: | ---: | ---: | --- |
| 5 秒 | 100（50/50） | 50 | 1,690/9,676 | 2 | `1cac5b0438aeab4cb7ab477dfcfaec29a0ced562c56d3581a9c91ee1f1d317ff` |
| 30 秒 | 593（293/300） | 293 | 1,690/22,085 | 7 | `bcbb488828ab698e675f06ea8878f33ce588e97c0ddb67a55960e0d9c3b45e1a` |

计时表以 ms 为单位。所有样本在同一配置执行。只用于对比离线 CPU 工作量，实际实时能力待独立实测。第二轮固定接口另外做过六次通过的独立矩阵，其 D 多相机批量路径和此处前向流式配置不同。 [第三轮逐次 CSV](evidence/timings-stream.csv) · [首份 30 秒试跑](first/timings.csv) · [第二轮接口矩阵](evidence/timings-batch.csv)

## 3. 跨组发布件

| 模块 | 正式六样本使用的固定提交 | 实际调用 |
| --- | --- | --- |
| A | `e29d83eee97e3e5c6bf9acabc38bee8c0f2ad2c6` | 前缀、同机计时、文件和画面核验 |
| B | `bc5b21b94b1dcf8b485353845413906d14172e02` | `build-recording`，20 ms 准入及 `validate-recording` |
| D | `4ad0eb2d528f57125785a9fcdfec70d8d25d2090` | `cfsd.geometry.stream`，同批前向观测、首块和完整事件 |
| E | `c76d57e33e624d48c411c906418f6a7aa7287a59` | `--a-package --offline --b-capture --d-export`，原生 `/sync` 页面 |

E 的首帧和侧视来自 `geometry_first_paint` 及 `view_switch_drawn`。30 秒首个样本的首次原始曝光为 `front-0000`、`1799999999000000123` ns，原片与 D 几何共用 `diy_b_synthetic_sensor_ns` 并各自显示截止。六次的首帧和切侧视分别报告 1,559 与 2,854 个实际变化像素。 [B 采集交接](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/bc5b21b94b1dcf8b485353845413906d14172e02/reports/DIY-B/round3/HANDOFF.md) · [D 首块交接](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/4ad0eb2d528f57125785a9fcdfec70d8d25d2090/reports/DIY-D/round3/HANDOFF.md) · [E 事件交接](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/c76d57e33e624d48c411c906418f6a7aa7287a59/reports/DIY-E/round3/HANDOFF.md)

## 4. 录屏和复跑

操作视频取正式 30 秒首样本，计时完成后独立启动。Chromium CDP 记录页面抵达墙钟，FFmpeg 7.1.5 输出 H.264 MP4，1000×700、24 fps、12.292 秒。记录 21 张有变化的浏览器画面，按录屏墙钟输出 295 帧。FFmpeg 全片解码通过。录屏代码提交为 `3d844216ba4b49e74679a9af5654c67183eaea79`。文件 SHA-256 为 `e485056b71e4b3bc266a3642ff0024eb32e84ac1a1be86b49be5b7751231ce36`。 [操作视频](operation.mp4) · [录屏记录](evidence/video.json) · [ffprobe](evidence/video-probe.json)

跟随和侧视同用 `front-0000`，原片曝光与几何截止均为 `1799999999000000123` ns。播放后暂停于 `front-0002`，曝光 `1799999999200000123` ns，几何仍显示此前已发布的 `1799999999000000123` ns。历史跳转在暂停态回到 `front-0000`，像素哈希复核通过。

本机输入为 `/workspace/scratch/diy-a-round2/sensor-release/capture`，已校验本地 A 依赖包为 `/workspace/scratch/diy-a-round2/demo-fresh`，主输出为 `/workspace/scratch/diy-a-round3/stream-matrix`。每个样本保留 B、D、E 输出、源/结果 SHA、日志、索引和浏览器事件。 [5 秒首样本阶段日志](evidence/cases/05s-01/d_fusion.log) · [30 秒首样本阶段日志](evidence/cases/30s-01/d_fusion.log)通过正式 B 生成命令复跑无需复制整包。 [完整复跑](HANDOFF.md)

```bash
"$DIY_PY" -B -m cfsd.repro.e2e --pipeline stream --durations 5 30 --repeats 3 \
  --recording "$DIY_RUN/recording" --root "$DIY_RUN/stream" \
  --a-package "$DIY_RUN/a-package" --git-store "$DIY_RUN/peers.git" --fetch \
  --b-sha bc5b21b94b1dcf8b485353845413906d14172e02 \
  --d-sha 4ad0eb2d528f57125785a9fcdfec70d8d25d2090 \
  --e-sha c76d57e33e624d48c411c906418f6a7aa7287a59
"$DIY_PY" -B -m cfsd.repro.e2e_video --mode sync \
  --matrix "$DIY_RUN/stream" --case 30s-01 --out "$DIY_RUN/video"
```

首份预跑的 B 原始错误是 `cfsd.sensors: Invalid view request links`，发生在 30 秒衍生快照 ID 与原版 view request 未一起重映射时。修复后重跑通过。先行 E 原始检查因 A 从同步检查结果的外层读取 `original_decoded` 而失败，改为读取当前选择后，正式矩阵通过。首次录屏退出时报 `Rendered MP4 failed format validation`。原始 H.264 标记为 `yuvj420p` 全范围，显式转换到标准限幅 `yuv420p` 后通过。独立失败目录及原始日志保留。 [B 预跑错误](evidence/first-failed-b-sync.log) · [E 预跑错误](evidence/first-failed-e-browser.log) · [首次录屏错误](evidence/first-failed-video.json) · [原始 FFprobe](evidence/first-failed-video-probe.json)

## 5. 许可和保护

程序合成数据来自 B 固定发布源码与共同录制，没有实际采集中的第三人。几何沿用 DIY 项目 Apache-2.0 源码及各组许可；本地 JS three.js 和 Spark 为 MIT，仍由第二轮固定依赖入口保留原许可。录屏只用程序合成原片、生成几何和原版几何占位车。环境保留私有 venv 和已有系统浏览器/FFmpeg。正式 Isaac 待测时按 B 的个人本机方案，仅交获准的观测资产并记录源模拟钟、采集墙钟、版本及深度/姿态来源。 [A 依赖许可](../../../cfsd/repro/NOTICE.md)
