# DIY-P0-A-001 · Agent A 结果

我把固定版本的原版合成器、导出器和 viewer 封装成一条 CPU 构建入口，交付可重建的 bundle、分阶段日志和精确源帧时钟。小场景实测了跟随、俯视及播放暂停，完整 60 帧场景生成、导出并在 Chromium 中看到跟随画面，发布截图使用内置几何车。真实 AV2、GPU 显存和画质、Windows/WSL2 及真实跨组对接留待验证。

- 正式任务版本 v1.0，任务发布于 `taskA` 的 `3100ef69d1acc26cd1e64f36bc34c6ec06cbc0dd`，任务单 blob `56a2d4963af8664e7f1908c68f30033c2db34f2a`。 [正式任务单](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/3100ef69d1acc26cd1e64f36bc34c6ec06cbc0dd/tasks/TASK.md)
- 唯一执行者 Agent A，Codex（GPT-6），2026-12-01（UTC+08:00），Codex Cloud 私有 Linux x86_64。
- 开发基线 `f85a15bfb09632c1699358f60fde584cc8795bbe`。成果分支 `exec/diy-a-repro`，实现提交 `fcf3cd9f34b62556146673c5ac593fd032ee9e73`，浏览器截屏修正 `98ecda52fa1762122fa9b5bb6bb16dceaaceac58`。最终 SHA 由分支头给出。 [成果分支](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/tree/exec/diy-a-repro)
- 新检出 `/workspace/scratch/diy-a-repro`，私有依赖及运行目录 `/workspace/scratch/diy-a-runtime`。使用 Python 3.12.14、NumPy 2.3.5、OpenCV Headless 4.13.0.92、Pillow 13.0.0、Playwright 1.62.0、系统 Chromium 156.0.8078.79（Debian 13）。浏览器渲染为 WebGL 2.0，ANGLE / SwiftShader 软件实现。
- 领取及开工记录为 17:41 后读取任务、回报身份、从指定 SHA 新建独立成果分支。交付以远端成果分支为凭。MAINLINE 审核及集成尚未进行。

## 1. 验收

| 验收项 | 状态 | 可核验结果 |
| --- | --- | --- |
| 全新私有目录用一条入口运行原版合成器、导出器、核验帧数和姿态及非空 SPZ | PASS | 小场景 12 帧，原版 60 帧。沿 X 方向原版从 2.00 m 到 46.25 m，所有 `T_we` 通过刚体与导出精度检查。 [小场景](evidence/build-small.json) · [原版](evidence/build-original.json) |
| 小场景可辨识画面、跟随、俯视、变帧和暂停 | PASS | 软件 WebGL2 实测，程序楼面、道路、动态对象和几何车可辨识。到 0.5832000000000116 s，前视从帧 0 到帧 7，动态 SPZ 累计切换从 1 到 5。 [跟随](evidence/small-01-follow.png) · [俯视](evidence/small-02-top.png) · [播放后暂停](evidence/small-03-playback-paused.png) · [浏览器输出](evidence/browser-small.json) |
| 原版场景浏览器载入，静态、动态和前视全部可用 | PASS | `ready=true`，静态 1,407,714，含动态活动 splat 1,452,770，前视 640 px，动态对象切换 1。首个完整用例达到 ready 用时 10016.773 ms。 [首次完整测试原始输出](evidence/browser-full-first-attempt.json) |
| 原版场景跟随画面与截屏 | PASS | 保持原版 viewer 与数据，使用 `dpr=0.42` 和 CPU 软件渲染。画面可辨识楼面、道路、动态对象与前视，HUD 显示 1.45M 活动 splat。 [完整场景跟随](evidence/full-01-follow.png) |
| 原版场景全量俯视和播放检查 | FAIL | 小场景交互通过。全量场景在软件 WebGL2 中达到 ready 并取得跟随截屏。全量连续俯视、播放、暂停测试分别受截图预算和 60 秒等待超时限制。自动播放触发后续帧请求，同时包含静态就绪和动态切换的断言未完成。 [全量播放原始诊断](evidence/browser-full-controls-attempt.json) · [自动播放请求](evidence/browser-full-autoplay-http.log) |
| 原版 GLB 与可分享几何占位分别记录 | PASS | 小场景同一时点分别截取原版 GLB 与几何车。原版浏览器状态 `glb=true`，私有截屏 SHA-256 为 `565311edd0c3fb793bf7b3c79cbb446ddb66da21c5e10538c45baa0295a383d7`，保存在本机 `/workspace/scratch/diy-a-runtime/private-car-capture/01-follow.png`。发布截图采用几何车。 [私有版原始状态](evidence/browser-private-glb.json) |
| 控制台、资源失败及离线条件 | PASS | 小场景用系统 TLS 验证并拦截履约时请求无失败。浏览器直连 jsDelivr 8 次证书错误，空缓存离线模拟 8 次网络断开并停在 Loading viewer。 [直连证据](evidence/browser-direct.json) · [冷离线证据](evidence/browser-offline-cold.json) |
| 旁路场景标识、源帧、时钟域、观测时刻及来源语义 | PASS | 纳秒用十进制字符串，12 Hz 源帧可重建。原版 timeline 的 `t` 保持秒。标明程序几何、合成前视及历史回放，另外记录观测与完成时钟域。 [原版旁路 JSON](evidence/scene_metadata.json) |
| 本地 GPU 预检缺设备、模型或数据时退出 | PASS | CPU-only 预检实际退出 1，记录无 `nvidia-smi`、11 项未装 GPU 依赖、缺三项 AV2 元数据、七路 RGB 和模型路径。 `started_gpu_pipeline=false`。 [预检原始 JSON](evidence/gpu-preflight.json) |
| Linux 命令、Windows/WSL2 差异、未来本地 GPU 复现命令、许可与交付路径 | PASS | 默认几何车，LICENSE/NOTICE 随构建复制。独立说明涵盖原版及替代资产。 [模块手册](../../cfsd/repro/README.md) · [许可记录](../../cfsd/repro/NOTICE.md) |
| Windows/WSL2、真实 GPU、AV2 画面、E/F 真实联调 | 未做 | 本轮使用合成同格式 fixture。上游的 RTX PRO 6000 测量仅作引用。 |

## 2. 分阶段实测

| 固定配置 | 生成耗时 ms | 导出耗时 ms | 原版前视帧 | 静态 splat | 动态文件 | 导出总字节 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 小，scale=0.3 / 12 帧 | 1490.803 | 1066.503 | 12 | 128558 | 6 | 2080232 |
| 原版，scale=1.0 / 60 帧 | 3875.493 | 15015.274 | 60 | 1407714 | 30 | 14012854 |

合成器种子 1，两组均为 12 Hz，原版生成命令为 `tests/web3d_synth.py`，导出命令为 `tools/export_web3d.py`。最终重建目录与浏览器所用早期目录的 timeline、静态 SPZ、所有动态 SPZ 和前视图经 `cmp` / `diff -r` 字节一致。原版 viewer 与两次部署的 SHA-256 一致，值为 `b104cb468ba03c43f84198bccd08ed73796d68791352d127a86b392bb73dbe50`。 [生成与导出原始日志](evidence)

E/F 可从 `/workspace/scratch/diy-a-runtime/final-original/bundle` 取得原版几何源包，从 `/workspace/scratch/diy-a-runtime/final-original/web/synth` 取得 `timeline.json`、`static.spz`、`objects/*.spz`、`front/*.jpg` 和 `scene_metadata.json`。从 Git 重建用下述命令。场景路径相对 Web 根为 `synth`。实际对象间隔为每 2 个源帧一次（6 Hz），这是原版 exporter 在 12 Hz 源输入及默认 `--obj-fps 10` 时的取样结果。

## 3. 复现及原始错误

```bash
# 独立 checkout，确认 origin 没有同名成果分支后，取精确基线。
git init /workspace/scratch/diy-a-repro
git -C /workspace/scratch/diy-a-repro remote add origin https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view.git
git -C /workspace/scratch/diy-a-repro fetch --no-tags origin f85a15bfb09632c1699358f60fde584cc8795bbe
git -C /workspace/scratch/diy-a-repro switch -c exec/diy-a-repro f85a15bfb09632c1699358f60fde584cc8795bbe

# 在成果代码可用后，从该 checkout 构建。每次重跑换空目录。
DIY_WORK=$(mktemp -d /tmp/diy-a.XXXXXX)
python3 -m venv "$DIY_WORK/venv"
DIY_PY="$DIY_WORK/venv/bin/python"
"$DIY_PY" -m pip install --no-cache-dir -r cfsd/repro/requirements-cpu.txt -r cfsd/repro/requirements-browser.txt
"$DIY_PY" -m pip check
OPENBLAS_NUM_THREADS=1 "$DIY_PY" -B -m cfsd.repro --profile small --out "$DIY_WORK/small"
OPENBLAS_NUM_THREADS=1 "$DIY_PY" -B -m cfsd.repro --out "$DIY_WORK/original"
OPENBLAS_NUM_THREADS=1 "$DIY_PY" -B -m unittest discover -s cfsd/repro/tests -v

# 各回环服务分别在自己的终端启动。
"$DIY_PY" -m http.server 8812 --bind 127.0.0.1 --directory "$DIY_WORK/small/web"
"$DIY_PY" -m http.server 8813 --bind 127.0.0.1 --directory "$DIY_WORK/original/web"
DIY_SMALL='http://127.0.0.1:8812/viewer3d.html?d=synth&play=0&dpr=1&car=0'
DIY_FULL='http://127.0.0.1:8813/viewer3d.html?d=synth&play=0&dpr=0.55&car=0'
"$DIY_PY" -B -m cfsd.repro.browser --url "$DIY_SMALL" --cdn direct --ready-timeout-ms 10000 \
  --expected-static 128558 --out "$DIY_WORK/browser-direct"
"$DIY_PY" -B -m cfsd.repro.browser --url "$DIY_SMALL" --cdn blocked --out "$DIY_WORK/browser-blocked"
"$DIY_PY" -B -m cfsd.repro.browser --url "$DIY_SMALL" --cdn verified --cache "$DIY_WORK/js-cache" \
  --expected-static 128558 --out "$DIY_WORK/browser-small"
"$DIY_PY" -B -m cfsd.repro.browser --url "$DIY_FULL" --cdn cached --cache "$DIY_WORK/js-cache" \
  --expected-static 1407714 --out "$DIY_WORK/browser-original"

# Phase 0 设备、模型与数据缺失的诊断。此例预期退出 1。
"$DIY_PY" -B -m cfsd.repro.gpu preflight --cpu-only --log "$DIY_WORK/absent-av2" \
  --hf-cache "$DIY_WORK/absent-hf" --yolo "$DIY_WORK/absent-weights.pt" --out "$DIY_WORK/gpu-preflight"
```

- Cloud Chromium 直连的原始错误为 `net::ERR_CERT_AUTHORITY_INVALID`（three.js、Spark 和其余六个入口模块），探针报 `Page.wait_for_function: Timeout 10000ms exceeded.`。系统 HTTPS 成功校验相同 CDN，探针用固定版本和记录的 SHA-256 供给浏览器。 [直连错误](evidence/browser-direct.json) · [依赖哈希](evidence/browser-small.json)
- 冷离线模拟的原始错误为 `net::ERR_INTERNET_DISCONNECTED`。完整场景首次证明从本地 CDN 缓存加载、解码和显示状态后，浏览器截图失败为 `Page.screenshot: Timeout 45000ms exceeded.`。 [离线诊断](evidence/browser-offline-cold.json) · [首次完整检查](evidence/browser-full-first-attempt.json)
- 仅查阅 Apple 模型的 HF 公开元数据时，`curl -fsSL --max-time 15 https://huggingface.co/api/models/apple/DepthPro2-L` 和 `…/DepthPro2-focal` 返回 `curl: (22) The requested URL returned error: 403`。GPU 环境或权重均未获取，未来以实际缓存中的不可变 revision 为准。 [上游加载代码](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/f85a15bfb09632c1699358f60fde584cc8795bbe/rv/depth.py)

- 原车模全量场景首次截屏也报 `Page.screenshot: Timeout 45000ms exceeded.`。随后在小场景改用 Chromium 的原生截图通道。首个重试因初始化脚本调用遗漏收到 `TypeError: window.__diyCapturePause is not a function`，已修复并重新取得画面。 [首次全量 GLB](evidence/browser-private-full-first-attempt.json) · [重试原始日志](evidence/browser-private-retry-error.json)
- 小场景原车模复现命令为 `python -B -m cfsd.repro --profile small --asset original-private --out <私有目录>`，按回环端口 8816 启动后运行 `python -B -m cfsd.repro.browser --url 'http://127.0.0.1:8816/viewer3d.html?d=synth&play=0&dpr=0.42' --cdn cached --cache <私有 CDN 缓存> --expected-static 128558 --original-car --initial-only --out <新私有输出目录>`。私有缓存用同命令的 `--cdn verified` 预热。 [原车模对照证据](evidence/browser-private-glb.json)

- 全量截图重试命令如下。其 `01-follow.png` 有效，后续全量操作与截图超出 240 秒外层时限，命令退出 124、无 stderr。 [完整场景跟随](evidence/full-01-follow.png)

```bash
timeout 240s "$DIY_PY" -B -m cfsd.repro.browser \
  --url 'http://127.0.0.1:8813/viewer3d.html?d=synth&play=0&dpr=0.42&car=0' \
  --cdn cached --cache "$DIY_WORK/js-cache" --expected-static 1407714 --out "$DIY_WORK/full-rerender"
```

- 另在同一完整 bundle 使用 `view=top&dpr=0.22&play=0`，经 Playwright 触发原版 `#play` 按钮。等待 `__fsd.t` 推进超过 0.3 秒、`objSwaps` 增加且前视文件名变化的组合条件时，原始错误为 `Page.wait_for_function: Timeout 60000ms exceeded.`。 [全量播放原始诊断](evidence/browser-full-controls-attempt.json)

- 以相同工具改用 `http://127.0.0.1:8813/viewer3d.html?d=synth&play=1&view=top&dpr=0.22&car=0` 首次打开全量自动播放，用 `timeout 100s` 运行 Playwright，并等待 `ready`、完整静态点数、`t>0.3`、`objSwaps>1` 和有效前视同时满足。HTTP 日志实际收到帧 26 的前视及后续动态资源请求。外层命令退出 124，未写出浏览器最终状态，无 stderr。 [自动播放回环 HTTP 日志](evidence/browser-full-autoplay-http.log)

## 4. 实测、引用与未验证

- **本机实测**　两档合成检查、浏览器操作、几何车、CDN TLS 与离线行为、预检负例、6 项模块测试，以及 Challenger 冻结底座校验。
- **引用的上游实测**　GPU 型号 RTX PRO 6000 Blackwell 96 GB，Difix 实时版约 30 fps，实测条件来自上游真车场景。 [上游复现文档](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/f85a15bfb09632c1699358f60fde584cc8795bbe/REPRODUCE.md#5-live-gpu-view-with-the-released-weights-way-b)
- **推断**　测试环境的证书信任链差异解释了同 CDN 的直接与校验代理结果。CPU WebGL2 的截图等待与 splat 数量和资源竞争相关，未做性能基准。
- **未验证**　实际笔记本型号和约 12 GB 显存时的训练、运行及质量，真实 AV2 场景和授权车模。正式 E/F 接口整合、B 校验器对本次 fixture 的集成。

## 5. 审核范围与依赖变动

依赖安装仅在 `/workspace/scratch/diy-a-runtime/venv`，浏览器使用现有系统 Chromium 与临时 profile，CDN 缓存、原始包和临时 HTTP 输出均在私有目录。PyTorch、模型和数据集未安装或下载。未调用实验室环境。原版核心及资产保持基线字节。

Challenger_localVLM、StreetNVS、localplanner 与原 NVS 成果分支分别保持 `51e79aa6a22c41a235eb5aaa765491e65f0dc685`、`fd002eafa62589bd84d44f87e4fc8461fcec3354`、`0e1fd0fff12f9fff7d55b174efd88a19e0cb7487`、`ba25930562984e1fb95b7aada60d74195d357267`。Challenger `python3 tools/check_base_hashes.py` 输出 `OK: 251 listed files checked, 0 problems`。 [核验日志](evidence/verification.log)

```bash
git log --format='%H %s' f85a15bfb09632c1699358f60fde584cc8795bbe..HEAD
git diff --name-status f85a15bfb09632c1699358f60fde584cc8795bbe..HEAD
git diff --check f85a15bfb09632c1699358f60fde584cc8795bbe..HEAD
git ls-remote --heads origin refs/heads/exec/diy-a-repro
```

完整文件清单见 [files.txt](evidence/files.txt)。只包含授权目录的新文件。提交与审核阶段可使用上面的命令核对完整 diff、父提交和远端引用。
