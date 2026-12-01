# DIY-P0-E-001 · 3D Viewer 与高时延观察

我交付了沿用原版 Three.js、Spark、相机预设和时间线的独立观察台，支持跟随、侧视、鸟瞰、自由轨道、原片切换和历史回看。CPU 软件 WebGL2 实际运行了模拟链路与离线缓存，并读入 A 的原版导出和 D 的两个发布快照，再通过 B 的正式样例和 D 的导出验证精确时钟、来源及投影掩码。真实传感器与网络、GPU、实车以及 C/F 实物图层仍未验证。

- 执行者 Agent E。任务版本 v1.0，发布分支 `taskE` 的任务提交 `2ad207249aecc1189b1880ecd098b1598db38548`，任务单文件对象 `1e29599c36b0f4e1ef419758597de085f2da1843`。
- 开发基线 `f85a15bfb09632c1699358f60fde584cc8795bbe`。成果分支 `exec/diy-e-viewer`。实现提交 `0fd21224397fc8d5e7c41c722e50b6aff7b56a02`，长快照 ID 布局修正 `35249453538b960caaa1ad9c0d11c42721bbabcb`。本报告及截图由同分支随后的提交交付，其 SHA 可用 `git log -1 --format=%H -- reports/DIY-E/RESULT.md` 核对。
- 2026-12-01（UTC+08:00）。Codex Cloud 私有 CPU 工作区，`nproc=5`。Python 3.12.14、NumPy 2.3.5、Pillow 13.0.0、OpenCV Headless 4.13.0.92、Node v24.22.3、Playwright 1.62.1、Chromium 156.0.8078.79、FFmpeg 7.1.5。浏览器为 WebGL 2.0 / ANGLE SwiftShader 软件实现。
- 变更全部为 `cfsd/viewer/`、`reports/DIY-E/` 下的新增文件。完整清单见 [FILES.txt](FILES.txt)，执行输出见 [TEST_LOG.txt](TEST_LOG.txt)，单机启动见 [README](../../cfsd/viewer/README.md)。

## 1. 验收

| 项目 | 状态 | 证据 |
| --- | --- | --- |
| 同一场景的跟随、侧视、鸟瞰、局部自由视角 | PASS | 渲染 60,000 个静态 splat 和当前帧动态 SPZ，相机坐标、切换断言和画面均已记录。[跟随](evidence/01-follow.png) · [侧视](evidence/02-side.png) · [鸟瞰](evidence/03-top.png) |
| 暂停回看、原片/几何、来源 | PASS | 播放后暂停冻结已显示帧，历史轴切换后动态对象随确认快照更新，原片取得 640 px 合成相机图。[原片](evidence/04-original.png) |
| 慢链路、空缓存、乱序、重试合并、超时和断连 | PASS | 无缓存离线时无 bundle 请求。注入迟到响应与动态 SPZ HTTP 503 时保留上一确认画面，缓存历史与最新确认标记独立。[空缓存](evidence/00-empty-cache.png) · [离线历史](evidence/07-offline-history.png) |
| PNG、MP4、未知掩码和 AI 开关 | PASS | 实际解码 320×180 MP4，像素及极性与 PNG 鉴别。缺失和不支持的掩码显示未知，AI 默认关闭。本次 AI 画面为合成占位。[视频掩码](evidence/05-video-mask.png) · [AI 占位](evidence/06-ai.png) |
| 数据年龄、采集/生成/接收、独立时钟、无损纳秒 | PASS | Node BigInt 纳秒断言通过。A 的相对钟及 B/D 的未知映射只能显示原值和钟域，年龄显示未知。原片和动态点示例证据见下节。 |
| 本地观察意图草稿 | PASS | 浏览器核对快照、地图坐标系及 30 秒有效期。Node 测试核对视角和源帧。请求审计仅有同源 GET。[离线草稿](evidence/07-offline-history.png) |
| A 的实际发布入口重新导出并消费 | PASS | 固定 A SHA 从头生成 12 帧、128,558 个静态 splat；Chromium 切帧并核对来源旁路、原片与动态点的分别计时。[A 画面](evidence/12-a-export.png) |
| D 发布的实际截止快照 | PASS | 固定 D SHA 的两套独立 SPZ、原片和投影 mask 在 Chromium 读回，历史切换与无 UTC 映射均覆盖。[D 画面](evidence/10-d-cutoff.png) |
| B 的正式 v1.0 旁路与 B→D→E | PASS | B 验证原始 ZIP，D 由同一份 observations.json 构建四个截止 bundle，E 按源帧和截止接收最后一份。浏览器读回 D 几何及 B 的独立侧视结果与 PNG mask。[交接画面](evidence/11-b-d-handoff.png) |
| 原版 HTML 与固定本地依赖 | PASS | HTTP 原版 HTML 和 timeline 分别通过 `cmp`，浏览器通过固定依赖重放原版，观察到播放推进和动态切换。[原版画面](evidence/09-upstream.png) |
| 原版 Chromium 直连 CDN | FAIL | 8 条模块请求均报 `net::ERR_CERT_AUTHORITY_INVALID`，随后 15 秒等待超时。失败命令及完整请求错误见下文和 [TEST_LOG.txt](TEST_LOG.txt)。增强入口和原版的本地依赖测试已通过。 |
| B 多帧掩码同步、实物 C/F、真实网络/GPU/实车、A 60 帧全量 E 交互 | 未做 | B 单图与独立 PNG/MP4 已实测。全量 A 的原版实测引用见下节。 |

## 2. 固定输入和实测结果

- **本机实测**。E 固定样例由基线合成器 RNG 种子 1、`--scale 0.45 --frames 18` 和原版 exporter 生成。输入 285,349 点，导出 60,000 静态 splat、18 张前视、18 份动态 SPZ，导出总计 1.37 MB。PNG 黑未知样点值 0，反极性 MP4 白未知样点值 255。
- **本机实测**。软件渲染条件下，一次超时配置 450 ms，页面实际记录 2108.2 ms 并保留原快照。本地依赖下原版播放从 0 前进到 0.4501000000000004 s，共切换动态对象 5 次，原版错误列表为空。计时为此轮单次样本。
- **本机实测**。A 固定提交 `859ccdba68159146ad4e37ec6e0a0895d0bfaab6` 的发布入口在本机重建小场景。查看 `f00003` 时原片为 `250000000 ns`，原 exporter 最近动态文件取 `f00004`，对应 `333333333 ns`。因此全序列视图明确标注几何可含后时段资料。
- **本机实测**。D 固定提交 `f7abdefdb0f62c83252b9c1f98ac3263e2da1582`。E 读回 `yard-run@1796100000000000123`（5,860 静态 splat）和 `yard-run@1796100000125000130`（9,824 静态 splat）。末帧相对时间 `0.1250 s`，采集钟域 `fixture_capture_ns`，数据年龄未知。
- **本机实测**。B 固定提交 `53a8dea4ff63d9538ea22c1a03e803792a5731b9` 的 ZIP 是合成交接样例。E 浏览器确认 `fixture-1` 的最后 bundle 有 4 个静态 splat，观测截止为 `1799999999100000124 ns · synthetic_rig_ns`，图层生成时间为 `1796119261542823984 ns · unix_epoch_ns`，年龄未知。两路时钟各自保留。
- **引用的上游实测**。A 报告的完整 60 帧原版场景静态数为 1,407,714，测得首个可用跟随帧；该轮全量连续俯视和播放组合断言未完成。[A 验收](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/859ccdba68159146ad4e37ec6e0a0895d0bfaab6/reports/DIY-A/RESULT.md)
- **推断**。在主线程繁忙的软件渲染条件下，模拟定时器的回调可能晚于配置期限。原始测量见日志。此往返包含排队、传输模拟和准备工作，实际网络端到端延迟需要单独测定。
- **未验证**。C/F 实物、真实相机标定、实际时钟映射、真实网络、GPU 和实车。这个原型只用于历史观察、固定投影掩码检查和本地意图草稿。

## 3. 复现命令

在私有检出从固定基线建 `exec/diy-e-viewer`。以下命令以 E 仓库根目录为工作目录，依赖和所有生成物在私有目录。使用现有 NumPy/Pillow/Chromium/FFmpeg/Playwright，OpenCV 与 JS 渲染依赖仅安装到 `DIY_RUN`。

```bash
export DIY_RUN=/workspace/scratch/diy-e-run
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -m pip install --disable-pip-version-check --no-cache-dir --only-binary=:all: --no-deps \
  --target "$DIY_RUN/python" opencv-python-headless==4.13.0.92
npm install --prefix "$DIY_RUN/js" --ignore-scripts --no-audit --no-fund --no-package-lock \
  --cache "$DIY_RUN/npm-cache" three@0.180.0 @sparkjsdev/spark@2.4.0
PYTHONPATH="$DIY_RUN/python" python3 -m cfsd.viewer.fixture --output "$DIY_RUN/acceptance" --frames 18 --scale 0.45
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s cfsd/viewer/tests -v
node --test cfsd/viewer/tests/state.test.mjs
node --check cfsd/viewer/static/observer.mjs
node --check cfsd/viewer/static/bridge.js
node --check cfsd/viewer/tests/browser.cjs
```

A/B/D 的固定私有参考检出用 `git fetch --depth=1 --filter=blob:none --no-tags origin <SHA>` 和 `git switch --detach FETCH_HEAD`，A 取 `cfsd/repro/`、原版 viewer、合成器、导出器和许可，B 取 `cfsd/sensors/` 与已发布 ZIP，D 取 `reports/DIY-D/web/`、两个 `build/*/source.json`、各 `support.png` 和 D 的本模块及基线 `rv/`、导出器。参考检出分别位于 `DIY_RUN/a-reference`、`DIY_RUN/b-reference`、`DIY_RUN/d-reference`。A 重新执行，原车模与交通资产未取。

```bash
(cd "$DIY_RUN/a-reference" && PYTHONPATH="$DIY_RUN/python" python3 -B -m cfsd.repro \
  --profile small --asset placeholder --out "$DIY_RUN/a-small")
mkdir -p "$DIY_RUN/b-sample"
unzip -q "$DIY_RUN/b-reference/reports/DIY-B/diy-b-sample.zip" -d "$DIY_RUN/b-sample"
B_INPUT="$DIY_RUN/b-sample/multi-rig"
PYTHONPATH="$DIY_RUN/b-reference:$PWD" python3 -m cfsd.sensors validate-result \
  --result "$B_INPUT/view/view_result.json" --snapshot "$B_INPUT/snapshot.json"
PYTHONPATH="$DIY_RUN/d-reference:$PWD" python3 -m cfsd.geometry build \
  "$B_INPUT/observations.json" "$DIY_RUN/d-from-b/build"
PYTHONPATH="$DIY_RUN/d-reference:$PWD" python3 -m cfsd.geometry export \
  "$DIY_RUN/d-from-b/build" "$DIY_RUN/d-from-b/web"
python3 -m cfsd.viewer.tests.b_library --b "$B_INPUT" --d "$DIY_RUN/d-from-b" --output "$DIY_RUN/b-library.json"
```

下列四台回环服务各用自己的终端。

```bash
python3 -m cfsd.viewer.serve --library "$DIY_RUN/acceptance/library.json" --deps "$DIY_RUN/js/node_modules" --port 8784
python3 -m cfsd.viewer.serve --bundle "$DIY_RUN/a-small/web/synth" --deps "$DIY_RUN/js/node_modules" --port 8783
python3 -m cfsd.viewer.serve --library "$DIY_RUN/b-library.json" --deps "$DIY_RUN/js/node_modules" --port 8782
python3 -m cfsd.viewer.serve --d-export "$DIY_RUN/d-reference/reports/DIY-D" --deps "$DIY_RUN/js/node_modules" --port 8785
```

```bash
DIY_URL=http://127.0.0.1:8784 DIY_A_URL=http://127.0.0.1:8783 \
DIY_B_URL=http://127.0.0.1:8782 DIY_D_URL=http://127.0.0.1:8785 \
DIY_CHROMIUM=/usr/bin/chromium DIY_ARTIFACTS="$DIY_RUN/verification-screens" node cfsd/viewer/tests/browser.cjs
DIY_HANDOFF_ONLY=1 DIY_A_URL=http://127.0.0.1:8783 DIY_CHROMIUM=/usr/bin/chromium \
DIY_ARTIFACTS="$DIY_RUN/verification-screens" node cfsd/viewer/tests/browser.cjs

cmp viewer/viewer3d.html <(curl -fsS http://127.0.0.1:8784/upstream/viewer3d.html)
cmp "$DIY_RUN/acceptance/web/timeline.json" <(curl -fsS http://127.0.0.1:8784/bundles/0/timeline.json)
sha256sum viewer/viewer3d.html tools/export_web3d.py tests/web3d_synth.py
(cd /workspace/Challenger_localVLM && python3 tools/check_base_hashes.py && git status --short --branch)
```

## 4. 失败、偏差与恢复

- 直连 CDN 的失败命令为 `DIY_DIRECT_CDN=1 DIY_URL=http://127.0.0.1:8780 DIY_CHROMIUM=/usr/bin/chromium DIY_ARTIFACTS=/workspace/scratch/diy-e-run/final-screens node cfsd/viewer/tests/browser.cjs`。three.js、Spark 等原始错误为 `net::ERR_CERT_AUTHORITY_INVALID`，后续等待为 `page.waitForFunction: Timeout 15000ms exceeded.`。保留证书校验，继续用已安装、固定版本的本地模块运行。完整原始错误见 [TEST_LOG.txt](TEST_LOG.txt)。
- 开发中的同一浏览器命令先后发现请求对象解构导致 `TypeError: Cannot read properties of undefined (reading '_fallbackOverrides')`，断连测试在软件渲染忙时因两个 Playwright 操作间已经确认第 9 帧报 `page.waitForFunction: Timeout 18000ms exceeded.`，以及冷启动渲染预算耗尽导致同样的等待超时。修正调用、同一事件注入断连和按帧准备后复验。
- 首次 `--deps` 启动报 `NameError: name 'read_json' is not defined`，已补导入。D 参考检出的 `git sparse-checkout add --no-cone` 报 `error: unknown option 'no-cone'`，复用已有 non-cone 配置后取到同样的固定文件。一次语法检查写错为 `node --check cfsd/viewer/static/browser.mjs`，报 `MODULE_NOT_FOUND`，随后用实际文件名复核。
- 固定投影遮罩在独立区域显示，任意自由视角无对应观测保证。B 的规范逐帧 PNG 视频序列同步暂按未知处理。全序列模式允许原版最近 SPZ 映射到后时段，独立截止模式要求每个截止单独场景包并核对显式源帧声明。

## 5. 许可和交付记录

运行时引用的原版 viewer SHA-256 为 `b104cb468ba03c43f84198bccd08ed73796d68791352d127a86b392bb73dbe50`。保留原 `LICENSE`、`NOTICE`、`LICENSES.md`。截图是程序合成场景和几何占位车，A/B/D 的输出只作为固定只读参考。JS 包、OpenCV wheel、运行资源及浏览器均在私有依赖目录或既有环境。未在成果分支打包模型权重、数据集、原 GLB 或第三方依赖。[模块 NOTICE](../../cfsd/viewer/NOTICE)

| 里程碑 | 记录 |
| --- | --- |
| 发布任务 | MAINLINE 的 `taskE`，上述任务提交 |
| 领取 | Agent E 在当前聊天回报身份、任务、版本、基线和成果分支 |
| 开工 | 独立检出固定 SHA 后开始 CPU 合成与原版桥接 |
| 交付 | `exec/diy-e-viewer` 上的实现、报告和证据 |
| 通过审核 | 未做，等待 MAINLINE 独立审核 |

Challenger_localVLM 核对 `OK: 251 listed files checked, 0 problems`。原 checkout 仍为 `51e79aa6a22c41a235eb5aaa765491e65f0dc685`，原 NVS-E 为 `81ef396808d1e64e6da3e4cce1fd95c9b4fa211f`，localplanner 为 `0e1fd0fff12f9fff7d55b174efd88a19e0cb7487`。只推送本组成果分支，验收时用 `git ls-remote` 核对。
