# DIY Reality View · 原版合成场景复现

此入口调用固定基线 `f85a15bfb09632c1699358f60fde584cc8795bbe` 的原版合成器、导出器和浏览器页面。场景为程序构造，前视 inset 是合成图片，车旁的蓝线为原版视图使用的轨迹显示。用作历史回放演示。高危现场事实和车辆动作仍需车端实测依据。 [上游 README](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/f85a15bfb09632c1699358f60fde584cc8795bbe/README.md)

## Linux · CPU

在 `exec/diy-a-repro` 工作树根目录运行。为虚拟环境、静态输出和浏览器证据各使用自己有权限的目录。Linux 实测使用 Python 3.12.14 和系统 Chromium。

```bash
DIY_WORK=$(mktemp -d /tmp/diy-a.XXXXXX)
python3 -m venv "$DIY_WORK/venv"
DIY_PY="$DIY_WORK/venv/bin/python"
"$DIY_PY" -m pip install --no-cache-dir -r cfsd/repro/requirements-cpu.txt
"$DIY_PY" -m pip install --no-cache-dir -r cfsd/repro/requirements-browser.txt
"$DIY_PY" -m pip check

# 小场景先试，原版配置为 scale=1.0、60 帧、12 Hz。
OPENBLAS_NUM_THREADS=1 "$DIY_PY" -B -m cfsd.repro --profile small --out "$DIY_WORK/small"
OPENBLAS_NUM_THREADS=1 "$DIY_PY" -B -m cfsd.repro --out "$DIY_WORK/original"
OPENBLAS_NUM_THREADS=1 "$DIY_PY" -B -m unittest discover -s cfsd/repro/tests -v
"$DIY_PY" -m http.server 8813 --bind 127.0.0.1 --directory "$DIY_WORK/original/web"
```

在支持 WebGL2、可通过 HTTPS 加载 jsDelivr 的浏览器打开 `http://127.0.0.1:8813/viewer3d.html?d=synth&play=0&dpr=1&car=0`。点 **Top** 俯视，点 **Tesla view** 回到跟随预设，点播放键开始回放。低性能机器可临时调低 `dpr`。三项离线测试保持服务在回环地址，使用另一个终端，保留前一步的 `DIY_PY`、`DIY_WORK` 值。

```bash
DIY_URL='http://127.0.0.1:8813/viewer3d.html?d=synth&play=0&dpr=0.55&car=0'
"$DIY_PY" -B -m cfsd.repro.browser --chromium /usr/bin/chromium \
  --url "$DIY_URL" --cdn direct --expected-static 1407714 --out "$DIY_WORK/browser-direct"
# 以系统信任链验签并在本机拦截履约，保留原版 HTML 与 import map。生成 CDN 缓存、哈希及画面。
"$DIY_PY" -B -m cfsd.repro.browser --url "$DIY_URL" --cdn verified \
  --cache "$DIY_WORK/cdn-cache" --expected-static 1407714 --out "$DIY_WORK/browser-verified"
# 模拟首次离线，回环服务保留，外部 CDN 连接失败是此用例预期。
"$DIY_PY" -B -m cfsd.repro.browser --url "$DIY_URL" --cdn blocked --out "$DIY_WORK/browser-blocked"
# 从已有本地 CDN 缓存履约，依赖字节不会再次通过网络读取。
"$DIY_PY" -B -m cfsd.repro.browser --url "$DIY_URL" --cdn cached \
  --cache "$DIY_WORK/cdn-cache" --expected-static 1407714 --out "$DIY_WORK/browser-cached"
```

`direct` 是 Chromium 原生联网；`verified` 和 `cached` 是 Playwright 的测试路径。后两者不修改原版 viewer 字节。普通浏览器以空缓存离线启动时仍会向 CDN 请求原版 import map 的模块。三种浏览器证据包括 console、页面错误、HTTP 错误、失败请求、WebGL 渲染器和打开页面后的状态。有效运行还验证合成地图和动态对象到达、跟随按钮切换、俯视改变 3D 画面，以及回放时前视文件、动态对象和时间变化。CPU 软件渲染的帧率只用于这个烟测。

原车模仅供私有对照。用 `--asset original-private` 构建另一套私有目录，再用独立的回环端口启动服务器；打开命令生成的 URL（省略 `car=0`）。要保存原车模证据，在浏览器探针中添加 `--original-car --initial-only`，探针要求原版调试状态确认为 GLB 已加载。分支及可分享演示使用 `--asset placeholder`。被发布的演示用内置几何车体，默认构建目录内无 `assets/car.glb`。部署目录保留原版 LICENSE 与 NOTICE。 [许可说明](NOTICE.md)

## 给 E / F 的交付路径

`--out` 指定的全新目录包含：

| 相对路径 | 数据 |
| --- | --- |
| `bundle/timeline.json`、`bundle/static.npz`、`bundle/objects/*.npz`、`bundle/front/*.jpg` | 原版生成器输入包，局部米制坐标，`T_we` 行主序 ego-to-world |
| `web/synth/timeline.json`、`web/synth/static.spz`、`web/synth/objects/*.spz`、`web/synth/front/*.jpg` | 原版 exporter 格式，媒体路径相对 `timeline.json` 所在目录，静态 SPZ 为 gzip legacy v2 |
| `web/synth/scene_metadata.json` | 旁路 scene/snapshot ID、逐帧来源与对象时间重采样映射、采集时钟域、最后观测时间、单独的完成时钟、来源和确认状态 |
| `web/viewer3d.html`、`web/LICENSE`、`web/NOTICE` | 原版静态页面及许可 |
| `build_result.json`、`generate.log`、`export.log` | 依赖版本、命令、退出状态、阶段耗时和文件核验 |

原版 `t` 保留相对秒，导出器四舍五入到小数点后 4 位。旁路的 12 Hz 源帧索引和原点可重建采集时钟。纳秒值四舍五入为整数后，以十进制字符串存储，JavaScript 需要计算时使用 `BigInt(value)`。例如原版 60 帧最后一帧为 `"4916666667"` ns，与 UTC 无映射。snapshot ID 由任务基线和固定生成参数的规范序列计算。场景程序构造、原始观测/几何重建/AI 修复/AI 补全状态分别写入 provenance；确认状态独立写入 `observation_status`。默认 exporter 的目标对象频率为 10 Hz，实测 12 Hz 输入按其间隔阈值保留每隔一帧，对应 6 Hz，浏览器按 timeline 的文件引用取最近导出帧。

## Windows / WSL2

Windows Python 3.12 可使用 `py -3.12 -m venv .venv`，PowerShell 用 `& .\.venv\Scripts\python.exe -m …`，目录用 Windows 路径。用 Chromium 系浏览器打开同一回环 URL。自动化入口 `--chromium` 可指定 Windows Chrome/Chromium 的完整 exe 路径，CPU 渲染参数是否生效以报告里实际 WebGL renderer 为准。WSL2 走 Linux 命令，在 WSL 的私有 Linux 文件系统保存大量小文件。Windows 浏览器能否经 localhost 访问取决于 WSL2 网络/转发配置，可先在宿主浏览器打开本机地址核对。Windows 和 WSL2 均待实机验证。

## Phase 1 · 本地 GPU 预检与官方几何导出

Phase 0 可用 `preflight --cpu-only` 记录缺少的设备、数据、文件及依赖，退出 1 并写出 `gpu_result.json`。未来在批准的本地 NVIDIA 环境，以私有 venv 安装上游 `pyproject.toml` 与 `scripts/pod_setup.sh` 所列的运行依赖。确认 PyTorch CUDA wheel、CUDA 工具链/nvcc、编译器、nvdiffrast、gsplat 兼容。Windows 建议从 WSL2 验证 NVIDIA 驱动透传和 Linux wheel；设备名、实际显存、CUDA 可用性留待相应电脑核对。上游 RTX PRO 6000 Blackwell 96 GB 的运行记录来自作者，约 12 GB 为设计预算。上游一次性 pod 安装脚本会修改系统环境，私有机器上逐项安装到自己的 venv。 [上游 GPU 手册](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/f85a15bfb09632c1699358f60fde584cc8795bbe/REPRODUCE.md)

准备授权 AV2 Sensor 单个日志（例如 Pittsburgh val `04994d08-156c-3018-9717-ba0e29be8153`），保留两个 calibration Feather、`city_SE3_egovehicle.feather` 和七路带纳秒文件名的 JPEG。准备私有 Hugging Face 缓存中的 `apple/DepthPro2-L`（`config.json`、`model.safetensors`）、`apple/DepthPro2-focal`（`model.safetensors`）及授权 YOLO11x-seg `.pt`。将实际缓存的 `refs/main` 与对应不可变 snapshot 一并保留。未来运行会设置 HF offline，并把 YOLO、Torch、缓存和输出写到该次运行目录。只有所选 GPU、依赖、模型及输入均通过初步检查才进入原版子进程。模型文件体积、缓存完整性、驱动和张量加载仍需真实运行验证。 [AV2 条款](https://argoverse.github.io/user-guide/terms_and_conditions.html) · [Depth Pro 2](https://github.com/apple-aiml-research/ml-depth-pro-2)

```bash
# 在任务 checkout，设置拥有权限的 DIY_GPU_PY、DIY_AV2_LOG、DIY_HUB_CACHE、
# DIY_YOLO_PT、DIY_GPU（物理序号或 GPU UUID）、DIY_PHASE1_WORK。
"$DIY_GPU_PY" -B -m cfsd.repro.gpu preflight --gpu "$DIY_GPU" --log "$DIY_AV2_LOG" \
  --hf-cache "$DIY_HUB_CACHE" --yolo "$DIY_YOLO_PT" --out "$DIY_PHASE1_WORK/preflight"
"$DIY_GPU_PY" -B -m cfsd.repro.gpu run --gpu "$DIY_GPU" --log "$DIY_AV2_LOG" \
  --hf-cache "$DIY_HUB_CACHE" --yolo "$DIY_YOLO_PT" --frames 32 --out "$DIY_PHASE1_WORK/av2-32"
"$DIY_GPU_PY" -m http.server 8815 --bind 127.0.0.1 --directory "$DIY_PHASE1_WORK/av2-32/web"
# http://127.0.0.1:8815/viewer3d.html?d=av2&car=0
```

`run` 配方调用 `run.py av2`（Depth Pro 2-L、35 m、动态分割、CUDA fuse、0.08 m voxel）和 `tools/export_web3d.py`，是上游 scene bundle 阶段的 32 帧起步版本。完整地图训练、验证数据和带 Difix 的实时服务按上游文档另测；其 1.7 GB fixer 权重及包版本约束独立管理。真实数据版本同样应将原始源帧及纳秒时钟保留在项目旁路，避免从浮点 timeline 反推。Phase 1 录入各 GPU 阶段耗时、峰值显存、真实素材许可和观看效果。 [原版场景与训练阶段](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/f85a15bfb09632c1699358f60fde584cc8795bbe/REPRODUCE.md#5-live-gpu-view-with-the-released-weights-way-b)
