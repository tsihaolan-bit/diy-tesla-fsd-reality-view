# Agent A 第三轮 · 可复跑计时交接

首份结果使用第二轮 30 秒程序合成录制，B 规范化、D 建图与导出、E 浏览器完成首帧和切侧视。D 首个可用中间快照从建图子进程启动计 506.344 ms。E 从导航到有效帧 4979.171 ms，从侧视按下到新视角完成绘制 1112.011 ms。离线开始到 E 有效帧 25426.191 ms。首份验收运行时 A 工具尚在工作树中，后续矩阵会给出干净提交。数据不是正式 Isaac。 [首份计时 JSON](first/benchmark.json) · [CSV](first/timings.csv) · [场景索引](first/index.json)

准备 venv，执行当前成果分支中的命令。第二轮输入可直接复用，也可从发布的 B 检出重新生成。保留私有目录，`--fetch` 只在计时前取指定的正式 Git SHA，断网复跑可省略并复用私有对象库。A 的本地 JavaScript 由第二轮离线入口生成，并在计时开始前校验。

```bash
DIY_RUN=$(mktemp -d)
python3 -m venv "$DIY_RUN/venv"
DIY_PY="$DIY_RUN/venv/bin/python"
"$DIY_PY" -m pip install --no-cache-dir -r cfsd/repro/requirements-cpu.txt -r cfsd/repro/requirements-browser.txt
# 在私有目录检出固定 B 提交，生成仅含观测的合成录制。
DIY_RUN=$(realpath "$DIY_RUN")
B_CHECKOUT="$DIY_RUN/b-src"
git init "$B_CHECKOUT"
git -C "$B_CHECKOUT" fetch --no-tags --depth=1 \
  https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view.git \
  22defd75b53ae9251b6a07d4a6e7f05f394b2a16
git -C "$B_CHECKOUT" switch --detach FETCH_HEAD
(cd "$B_CHECKOUT" && OPENBLAS_NUM_THREADS=1 "$DIY_PY" -B -m cfsd.sensors.capture_sequence \
  --variant full --seed 42002 --output "$DIY_RUN/recording")
(cd "$DIY_RUN/recording" && sha256sum -c SHA256SUMS --status && sha256sum SHA256SUMS)
OPENBLAS_NUM_THREADS=1 "$DIY_PY" -B -m cfsd.repro.offline prepare --profile small --root "$DIY_RUN/a-package"
"$DIY_PY" -B -m cfsd.repro.e2e --recording "$DIY_RUN/recording" --root "$DIY_RUN/first" \
  --a-package "$DIY_RUN/a-package" --git-store "$DIY_RUN/peers.git" --fetch \
  --b-sha 22defd75b53ae9251b6a07d4a6e7f05f394b2a16 \
  --d-sha dd92ce677cd34edb308c7ed59e9aa8e134f2f8a2 \
  --e-sha 01674670aa52625bf58da309f7fecfa039cd1bb2 \
  --durations 30 --repeats 1
```

`benchmark.json` 与 `timings.csv` 每次运行完成即更新。每次的 `result.json`、CLI 日志和 `d/web/index.json` 另存。跑完整矩阵时改用新根目录，并传 `--durations 5 30 --repeats 3`。每档以同一源起点截取真实曝光，保留两档各自的输入规模和哈希。不会把前缀媒体重采样成同一个数量。

工具读取 B 已规范化前的只读观测目录或其 ZIP。正式 Isaac 必须使用负责人授权的原录包并经 B 转成 `capture.json`、`calibration.json` 及引用的观测资源，再由 A 按同一命令计时。原生 ROS 2 bag 转换归 B。只有一条相机流时通过 `--front-camera <id> --admission diagnostic` 选择单相机诊断兼容路径。此处没有正式 Isaac 运行结果。

## 第三轮 D/E 接口

D 的 `first_chunk_ready` 在首次 SPZ 可读、校验和发布之后发出。E 的同步页以实际帧缓冲差分证明几何首帧和切侧视。使用 `--pipeline stream` 可按同一组参数测两档。前向 RGB-D 用于 D 建图，已录其他相机仍留在 B 和 E 的原片索引。录屏单独运行。

```bash
"$DIY_PY" -B -m cfsd.repro.e2e --pipeline stream \
  --recording "$DIY_RUN/recording" --root "$DIY_RUN/stream" \
  --a-package "$DIY_RUN/a-package" --git-store "$DIY_RUN/peers.git" --fetch \
  --b-sha bc5b21b94b1dcf8b485353845413906d14172e02 \
  --d-sha 4ad0eb2d528f57125785a9fcdfec70d8d25d2090 \
  --e-sha c76d57e33e624d48c411c906418f6a7aa7287a59 \
  --durations 5 30 --repeats 3
"$DIY_PY" -B -m cfsd.repro.e2e_video --mode sync --matrix "$DIY_RUN/stream" \
  --case 30s-01 --out "$DIY_RUN/video"
```

浏览器为系统 Chromium，录制需要系统 FFmpeg（libx264）和 ffprobe。每次测时使用新的浏览器上下文和输出目录，重用已验证的同一套本机 JS，未清空 OS 页缓存。D 分段融合与原版 export 校验的内部用时另列，端到端结果直接取同机单调时钟起止。视频独立使用本地 E 同步页；相机原片时刻与历史几何截止分别通过页面标签和相同像素验证。

[正式验收](RESULT.md) · [操作视频](operation.mp4)
