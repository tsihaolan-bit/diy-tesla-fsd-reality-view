# DIY-P0-A-002 · Agent A 第二轮结果

我交付了可准备、校验、复用和重试的原版离线演示，以及从 B、D、E 固定交付重建的传感器离线回放。12 帧与 60 帧轻量档完成两次打开、三种视角、历史跳转和播放暂停，30 秒共同记录完成 B→D→E 的 CLI 和画面核对。原版全量的连续交互用例仍受 CPU 软件渲染超时限制，C/F 可选图层和真实硬件留待验证。

- 正式任务 v2.0，任务提交 `64af33483bb2912f2b495eb9f9f651901aabab22`，开发基线 `859ccdba68159146ad4e37ec6e0a0895d0bfaab6`。 [任务单](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/64af33483bb2912f2b495eb9f9f651901aabab22/tasks/TASK.md) · [首轮报告](../RESULT.md)
- Agent A，2026-12-01（UTC+08:00）。首个可复跑入口先推送于 `a89dbb8a4675a2e67865d19be232d70e0986a976`，再完成原版压力及跨组验收。本报告所在成果分支为 `exec/diy-a-repro`。 [复跑入口](HANDOFF.md)
- 本轮代码提交 `a89dbb8a4675a2e67865d19be232d70e0986a976`、`fce3b7f491ac8caffe65b44841d46db3e3b34498`、`ba2b2f79e7376aad09c480594f27ee8204e74590`、`b770961cb2740a3dd098151f73222b5587edb008`、`2541365adbfafd7cd1ff0cc7903b7ea44b42233c`。最后一个是正式 B→D→E 黑盒测试实际执行的 A SHA，执行时模块目录干净。最终报告提交可用 `git rev-parse exec/diy-a-repro` 查询。 [文件清单](evidence/files.txt)

## 1. 验收

| 验收项 | 状态 | 实际结果 |
| --- | --- | --- |
| 全新目录准备、离线两次打开、可辨识首帧、跟随/侧视/俯视、播放暂停、历史跳转 | PASS | 新目录直接下载并逐项验 SHA。离线原版回放以 Chromium DNS 阻断和服务 CSP 限制外部请求。12/60 帧轻量均通过，页面无外部请求和资源错误。 [冷准备](evidence/prepare-clean.json) · [12 帧探针](evidence/browser-12-lite.json) · [60 帧探针](evidence/browser-60-lite.json) |
| 删去必需文件及重试 | PASS | 从新复制的运行目录删 `synth-lite/static.spz`，verify 和 replay 都退出 1 并指明路径。无网络 prepare 复用 17 个依赖、原始和轻量导出缓存，仅恢复该 SPZ。启动修复包并从新端口取回同 SHA 的静态资源。 [失败](evidence/replay-failed.json) · [重试](evidence/repair.json) · [重新启动后文件 SHA](evidence/repaired-http-sha256.log) · [重启首帧](evidence/browser-repaired.json) |
| 原版 12/60 两档、源文件追溯及轻量档 | PASS | 原版静态点 128,558 / 1,407,714，轻量 55,000，动态点上限分别 43,032 和 3,000。保留未降采样的文件、原始 bundle、源快照 ID、命令和逐文件 SHA。 [12 帧信息](evidence/package-12-frames.json) · [60 帧信息](evidence/package-60-frames.json) |
| 全量和轻量压力、同时间轨迹截图 | PASS | 同一初始姿态和三种原版视角各取得全量/轻量一对截图。全量侧视和俯视在独立进程补测。冷、热和阶段耗时见第 2 节。 |
| 全量连续交互 | FAIL | 全量 60 帧冷、热页面都达到首帧状态，包含截图、热启动和交互的整段命令在历史跳转阶段超过 220 s，退出 124。全量性能与轻量档独立判定。 [分阶段日志](evidence/browser-60-full-timeout.json) |
| 同一 30 秒输入实际执行 B→D→E 并核对开头、中段、结尾 | PASS | 最新固定 B/D/E 重跑完成。浏览器核对四个时点，包含开头、中段、结尾和前相机缺帧，显示的原片 RGBA 与 B 对应原片逐字节一致。 [浏览器原始结果](evidence/browser-sensor-release.json) |
| B 正式错时负例 | PASS | `skew33` 录制哈希与发布一致，严格准入对 33 ms 错时记录返回 2，0 个同步组，未发布 Rig。 [负例原始日志](evidence/b-skew33-admission.log) |
| C/F 图层、GPU、真实传感器与实车 | 未做 | 本轮原版和几何基础回放均可单独运行。C/F 是可选扩展。 |
| 文件范围、回归、冻结底座 | PASS | 9 项本机 CPU 测试通过，冻结底座 251 个文件检查通过。仅新增/更新 A 专属目录，第一轮报告保持原样。 [检查日志](evidence/verification.log) |

## 2. 原版离线验证

`prepare` 先核对 three.js 0.180.0、Spark 2.4.0 的依赖和许可，再调用既有入口生成源场景，随后调用原版 exporter 单独输出轻量档。`verify` 独立核验原版、轻量版和本地依赖完整性。`replay` 只监听回环且设置 CSP。原版储存文件和代码保留，生成的 HTML 部署副本将 CDN 路径换为本地路径。几何自车由原版 viewer 绘制，未复制授权不明的 GLB。依赖均放在私有目录。 [浏览器依赖锁](../../../cfsd/repro/browser-lock.json) · [项目许可记录](../../../cfsd/repro/NOTICE.md)

硬件为 Codex Cloud Linux x86_64、5 个可见逻辑 CPU。沿用第一轮私有 venv，Python 3.12.14、NumPy 2.3.5、OpenCV Headless 4.13.0.92、Pillow 13.0.0、Playwright 1.62.0、Chromium 156.0.8078.79。WebGL2 使用 ANGLE / SwiftShader 软件渲染。每项单次观测，场景、页面冷/热和脚本路径固定，运行间会有 CPU 竞争。冷表示新的 Chromium 上下文，热表示同一浏览器上下文中的新页面。下表以 ms 记录从导航到探针观察到的各阶段。截图耗时另计。属于本地回放，旧源模型运行、真实传感器或生产网络时延均不在这些测量内。

| 运行 | DOM | 静态解码 | 首次动态可用 | 首帧 | 截图 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 12 帧轻量 · cold | 1915.52 | 4605.955 | 4924.024 | 6190.058 | 4379.992 |
| 12 帧轻量 · warm | 1141.083 | 3722.996 | 3945.49 | 5475.805 | — |
| 12 帧轻量 · side | 1095.107 | 3829.623 | 4045.641 | 4919.202 | 3799.93 |
| 12 帧轻量 · top | 1093.806 | 3449.015 | 3556.39 | 7410.415 | 5866.975 |
| 60 帧轻量 · cold | 1203.928 | 4824.891 | 4950.532 | 7232.357 | 5404.294 |
| 60 帧轻量 · warm | 1156.076 | 3546.79 | 3655.425 | 7156.21 | — |
| 60 帧轻量 · side | 1172.341 | 3523.179 | 3631.744 | 5372.939 | 3975.24 |
| 60 帧轻量 · top | 993.237 | 3389.912 | 3394.964 | 4112.613 | 3180.728 |
| 60 帧全量 · cold | 882.402 | 3836.695 | 3848.141 | 9977.916 | 125182.895 |
| 60 帧全量 · warm | 1283.929 | 4934.085 | 4937.771 | 17184.969 | — |
| 60 帧全量单项侧视 · side | 1691.908 | 7914.409 | 7922.5 | 17792.723 | 107147.005 |
| 60 帧全量单项俯视 · top | 5765.203 | 7595.145 | 9601.966 | 75666.111 | 102309.127 |

12 帧轻量视口 768×512、canvas 422×281，60 帧对照视口 768×512、canvas 322×215。12 帧轻量热启动的历史跳转为 8533.0 ms，播放暂停为 12251.907 ms。60 帧轻量为 5009.485 与 10214.977 ms。两档回放均验证前视和对象切换，并确认暂停固定播放头。侧视和俯视通过原版相机预设另开同一时刻 `t=0`。轻量档画面仍可辨识，稀疏楼面表现与全量有明显差异。

| 同时刻视角 | 55,000 静态点 | 1,407,714 静态点 |
| --- | --- | --- |
| 跟随 | [轻量](evidence/lite-follow.png) | [全量](evidence/full-follow.png) |
| 侧视 | [轻量](evidence/lite-side.png) | [全量](evidence/full-side.png) |
| 俯视 | [轻量](evidence/lite-top.png) | [全量](evidence/full-top.png) |

## 3. 实际跨组联调

| 角色 | 实际验收 SHA |
| --- | --- |
| A | `2541365adbfafd7cd1ff0cc7903b7ea44b42233c` |
| B | `22defd75b53ae9251b6a07d4a6e7f05f394b2a16` |
| D | `dd92ce677cd34edb308c7ed59e9aa8e134f2f8a2` |
| E | `01674670aa52625bf58da309f7fecfa039cd1bb2` |

B 的 `diy-b-turn-occlusion` v2.0、seed 42002，以真实发布的 CLI 生成，并经 `build-recording` 与 `validate-recording` 严格准入。它是程序构造的双相机录制，名义 10 Hz、64×40，输出 front 293 帧和 left 300 帧。所有 1195 个录制文件逐项校验，`SHA256SUMS` 的哈希为 `1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad`，与 B 公布的一致。3 秒先行输入为 `f1296f5d5c302b0a68b8bc3d146de9f52828d12a476970de5a1ac919a3019da9`。工作区中只把 B 规范化的观测目录与旁路交给 D，未生成或传入评估真值。 [B 正式交接](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/22defd75b53ae9251b6a07d4a6e7f05f394b2a16/reports/DIY-B/round2/HANDOFF.md) · [正式执行记录](evidence/sensor-release.json)

D 使用严格同步、0.12 m 体素、`--key-every 100` 和 conservative 配置遍历完整录制，保留六个截止快照，包含前相机缺帧与恢复。B→D 的 Rig 簿 `observations.json` SHA 为 `3ff455b5bb3363294f5929ae3d14667fc0562f5643d2cc1e65a2d41fb262d53c`，D→E 的 Web index SHA 为 `fe544283f27ee38e4f091393d1de2777edf60649100242cf240872b75d97f6fc`，E 的 `--inspect` 目录 SHA 为 `1220e963b299f64f1311bde6295b7f30b81da74f3821f628de9b2dc58ff881db`。拿本机生成的 index 和六个静态 SPZ 与 D 的真实 Git 发布件逐文件比较，字节均一致。D 源代码更新前也独立验过同一数据与 E，版本见第一条实测 JSON；正式验收已重新锁定并从更新后的 D 提交重建。 [D 发布件对比](evidence/d-published-reproduction.log) · [先行三组浏览器](evidence/browser-sensor-first.json)

先用首轮固定的 B/D/E 重放同一小样，独立生成四个 D 截止快照并读取 E 的 HTTP 目录。首轮 SHA、输入哈希及启动重试均保留在日志。第二轮最终 E 用新发布的 `--a-package` 读取 A 的真实离线包并复验依赖。E HTTP 目录和 CLI 目录的 JSON 值一致。 [首轮小样](evidence/round1-pilot.log) · [A 包交接核验](evidence/e-a-package.log)

| 位置 | D 截止/观测时刻 ns | E 实际核对的相机 | 画面 |
| --- | --- | --- | --- |
| 开头 | `1799999999007000123` | front-0000、left-0000 | [几何](evidence/sensor-000-geometry.png) · [原片](evidence/sensor-000-original.png) |
| 前相机缺帧 | `1800000011507000123` | left-0125 | [几何](evidence/sensor-002-geometry.png) · [原片](evidence/sensor-002-original.png) |
| 中段 | `1800000012207000123` | front-0132、left-0132 | [几何](evidence/sensor-003-geometry.png) · [原片](evidence/sensor-003-original.png) |
| 结尾 | `1800000028907000123` | front-0299、left-0299 | [几何](evidence/sensor-005-geometry.png) · [原片](evidence/sensor-005-original.png) |

在缺帧点，E 明确显示「无已确认前相机原片」，来源仍为 `left-0125`。观测钟域为 `diy_b_synthetic_sensor_ns`，画面相机时钟未替换成生成时钟。RGBA 核对覆盖实际显示的七张原片。无外部请求、资源错误或页面错误。 [完整浏览器证据](evidence/browser-sensor-release.json) · [B 严格验收输出](evidence/b-strict-validation.log)

B 程序生成 3376.902 ms、Rig 构建 3178.564 ms、Rig 验证 1320.351 ms，D 建图 9071.402 ms、Web 导出 1375.972 ms、E CLI 目录 215.273 ms。均为本机单次测量，几何建图、回放请求和浏览器绘制分开计时。没有 AI 推理计时。 [命令和阶段耗时](evidence/sensor-release.json)

## 4. 复跑及故障

在任务 checkout 下使用现有私有 venv 的 `$DIY_PY`，为每个测试指定独立 `$DIY_RUN` 目录。完整命令已放在先交付的 [HANDOFF.md](HANDOFF.md)。阶段日志与完整文件索引位于运行根目录。实测私有目录为 `/workspace/scratch/diy-a-round2` 下的 `demo-fresh`、`demo-original`、`demo-recovery` 和 `sensor-release`。包可按清单重新生成，无需传递整套录制、JS 或几何文件。

```bash
OPENBLAS_NUM_THREADS=1 "$DIY_PY" -B -m cfsd.repro.offline prepare --profile original --root "$DIY_RUN/demo-original"
"$DIY_PY" -B -m cfsd.repro.offline verify --root "$DIY_RUN/demo-original"
"$DIY_PY" -B -m cfsd.repro.offline replay --root "$DIY_RUN/demo-original" --port 8818

# 第二终端，lite 最先运行，full 压力有明确时限。
timeout 220s "$DIY_PY" -B -m cfsd.repro.offline_browser   --origin http://127.0.0.1:8818 --root "$DIY_RUN/demo-original"   --tier full --dpr 0.42 --viewport 768 512 --out "$DIY_RUN/browser-original-full"
# 重复命令改 --tier lite 和新输出目录。全量固定视角补测使用 --view side 或 --view top、timeout 245s。

# 缺文件测试，使用独立副本。
cp -a "$DIY_RUN/demo-small" "$DIY_RUN/demo-recovery"
rm "$DIY_RUN/demo-recovery/web/synth-lite/static.spz"
"$DIY_PY" -B -m cfsd.repro.offline replay --root "$DIY_RUN/demo-recovery" --port 8820
"$DIY_PY" -B -m cfsd.repro.offline prepare --no-download --profile small --root "$DIY_RUN/demo-recovery"
"$DIY_PY" -B -m cfsd.repro.offline verify --root "$DIY_RUN/demo-recovery"

"$DIY_PY" -B -m cfsd.repro.sensor_replay prepare --variant full --root "$DIY_RUN/sensor-release" --demo-root "$DIY_RUN/demo-small"
"$DIY_PY" -B -m cfsd.repro.sensor_replay replay --root "$DIY_RUN/sensor-release" --port 8824
# 第二终端运行严格本地浏览器探针。
timeout 180s "$DIY_PY" -B -m cfsd.repro.sensor_browser --root "$DIY_RUN/sensor-release"   --origin http://127.0.0.1:8824 --out "$DIY_RUN/browser-sensor-release"
```

- 首次浏览器探针使用 Playwright 的字符串求值轮询，被部署 CSP 拒绝，原始错误为 `EvalError: Evaluating a string as JavaScript violates ... 'unsafe-eval' is not an allowed source of script`。改用 CDP 直接读取页面状态，CSP 保持原样，轻量档重跑通过。 [原始 CSP 诊断](evidence/browser-first-csp-failure.json)
- 先行短片第一次 `sensor_replay prepare --variant short` 在 A 自有核对抛出 `Build and Web source differ for s00000`。D 的 Web sidecar 合规地省略了建图投影清单。A 改为核对相同字段，重试复用已验证的 B/D 阶段并通过。 [失败及命令](evidence/short-first-contract-attempt.json) · [复用后记录](evidence/sensor-short.json)
- 全量连续命令为上方 `timeout 220s ... --tier full`，真实返回 124，无 stderr，进度文件记录已进入 `history_jump`。单独视角的退出状态见 [退出记录](evidence/stress-exits.log)。B 错时负例可用固定 B 的 `python -m cfsd.sensors.capture_sequence --variant skew33 --seed 42002 --output <dir>` 生成，再执行 `build-recording --manifest <dir>/capture.json --calibration <dir>/calibration.json --output <new-rig>`。原始拒绝项为 `outside_strict_tolerance: 23`，退出 2。 [错时校验](evidence/b-skew33-admission.log)

## 5. 审核与证据类型

- **CPU 实测**　两组离线原版包、恢复、实际 Chromium 像素与 B 原图对照、D 发布件字节对照、最终 CLI SHA 和 9 项回归。原版模拟街景与 B 的模拟录制均为程序构造。独立回放不依赖 C/F。
- **待补测**　完整点数下连续历史跳转和播放暂停的组合用例、真实采集、真实笔记本与 GPU、C/F 可选增强集成。
- 原版 viewer、exporter、上游源码、任务发布分支、冻结底座及第一轮报告保持原有版本。查看 [本轮完整文件清单](evidence/files.txt)，保护仓库 HEAD 和冻结哈希检查记录于 [验证日志](evidence/verification.log)。无合并提交。
