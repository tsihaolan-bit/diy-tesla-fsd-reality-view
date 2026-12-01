# DIY Reality View 异步观察台

第二轮使用 `--library` v2.0 或 `--d-export` 配合 `--b-capture`、`--c-results`。两种入口共用同一记录校验。浏览器可按真实相机和曝光切换原片，回放 C 的分类对照，按视频 PTS 检查 B 的掩码，并导出会话 JSON。使用 `--offline` 时选 `--deps` 或 A 的 `--a-package`，先校验本地依赖再启动。命令和实物证据见 [第二轮交接](../../reports/DIY-E/round2/HANDOFF.md) 和 [第二轮验收](../../reports/DIY-E/round2/RESULT.md)。

Agent E 的独立浏览器入口。运行时从固定基线读取 `viewer/viewer3d.html`，为其注入快照准备与确认接口，并复用原版 Three.js r180、Spark 2.4.0、第三人称、侧视、鸟瞰及 OrbitControls。观察台使用原版 `timeline.json` 的相对秒、位姿和文件索引。未修改原版文件，合成演示使用原版代码生成的白色几何占位车。

## CPU 启动

在 DIY 仓库根目录运行。依赖放到独立目录。默认样例为 18 帧合成街道和三个独立截止快照。需要 Python 3.11–3.13、Node.js 22+、有 WebGL2 的 Chromium 及 FFmpeg（含 libx264，仅生成 MP4 mask 样例）。

```bash
export DIY_RUN="$(mktemp -d)"
python3 -m venv "$DIY_RUN/venv"
"$DIY_RUN/venv/bin/python" -m pip install \
  numpy==2.3.5 pillow==13.0.0 opencv-python-headless==4.13.0.92
npm install --prefix "$DIY_RUN/js" --ignore-scripts --no-audit --no-fund --no-package-lock \
  three@0.180.0 @sparkjsdev/spark@2.4.0

OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 "$DIY_RUN/venv/bin/python" -m cfsd.viewer.fixture \
  --output "$DIY_RUN/sample" --scale 0.45 --frames 18
python3 -m cfsd.viewer.serve --library "$DIY_RUN/sample/library.json" \
  --deps "$DIY_RUN/js/node_modules" --port 8775
```

在运行服务的电脑上访问 `http://127.0.0.1:8775/`。默认入口从第一帧暂停，可播放、暂停、拖历史轴，选择第三人称、侧视、鸟瞰或自由轨道视角。选「原始前视」查看当前快照的原片，或在明确打开「显示 AI」后切换修复/补全占位。掩码显示为固定投影旁证，在任意三维视角不投射该掩码。实拍和合成示例分开标识。意图草稿由已确认且声明地图坐标系的快照生成，仅包含本地观察意图和 30 秒有效期。

「链路模拟」影响快照交付和确认，正常延迟 80 ms，弱网为 780±300 ms、种子 37、20% 丢包。乱序预设给交替请求加 1200 ms，超时预设在 450 ms 到期。数据年龄依赖画面对应的观测时刻及同域时钟，往返时间包含模拟排队和快照准备。后端滞后、断连或资源失败时保持已经确认的几何，未缓存快照显示状态提示。界面分别列出当前画面和已接收的最新时序快照。切换场景时重建状态，最多保留两个三维 bundle，浏览器只回放仍在缓存中的快照。

可直接加载 A 格式的原版 web 目录。检测到 `scene_metadata.json` 时保留 A 发布的 scene 和父快照 ID、原片及动态点源帧、精确采集与生成时钟；A 的相对时钟没有 UTC 映射时年龄显示未知。源帧详情可在快照标签上悬停查看。普通原版目录缺少旁路时来源和绝对时间保持未知。两者都明确标为全序列离线回放。CPU 软件渲染需要减少像素时可在增强入口加 `?dpr=0.55`。

```bash
python3 -m cfsd.viewer.serve --bundle "$DIY_RUN/sample/web" \
  --deps "$DIY_RUN/js/node_modules" --port 8775
```

`/upstream/viewer3d.html?d=/bundles/0&car=0&traffic=0&play=0` 直接提供原版 HTML。原版入口保留 jsDelivr 模块地址，增强入口使用 `--deps` 时从本机取得相同版本的模块。断开外网后，本机依赖和本机媒体仍可用于增强入口。

可直接打开 D 的已发布目录。入口读取 `web/index.json`、每帧未改动的 Web bundle、`build/<snapshot>/source.json` 和各固定相机投影的支持掩码。

```bash
python3 -m cfsd.viewer.serve --d-export /path/to/DIY-D \
  --deps "$DIY_RUN/js/node_modules" --port 8778
```

## 旁路元数据与跨组接入

`--library` 消费 E 的 v0.1 薄适配，`scene_id`、`snapshot_id`、来源、时钟及文件引用可从 A/B/D 产物映射进来，生成器的 `library.json` 给出完整示例。原版 `timeline.json`、SPZ 和媒体可原样使用。下面是一个独立截止记录的最小结构。

```json
{
  "schema_version": "0.1",
  "scenes": [{
    "scene_id": "recorded-scene",
    "title": "场景名",
    "source": "captured",
    "scope": "cutoff",
    "map_frame": "world_local",
    "snapshots": [{
      "snapshot_id": "snap-001",
      "bundle": "web-snap-001",
      "frame_index": 0,
      "clock_domain": "camera_hw_ns",
      "observed_until_ns": "1779999999010000013",
      "source_frames": [{
        "frame_id": "front-001",
        "captured_at_ns": "1779999999010000000"
      }],
      "front_frame_id": "front-001",
      "received_at_ns": "1779999999130000000",
      "received_clock_domain": "unix_epoch_ns",
      "layers": {
        "geometry": {"mask": {"path": "support/snap-001.png", "polarity": "white_observed"}},
        "ai_repair": {"result": "repair/view_result.json", "mask_polarity": "white_unknown"}
      }
    }]
  }]
}
```

- `bundle`、内联媒体和 `result` 相对 `library.json`。原版 timeline 资源相对 bundle，`view_result.json` 资源相对它自己的目录。带目录分隔符以外的特殊路径及出目录符号链接会被拒绝。源属性接受 `synthetic`、`captured` 和 `unspecified`。
- `offline_full_sequence` 允许多帧共用一个原版全序列 map，界面明确提示静态图可能含后时段资料。D 的 `cutoff` 模式使用每个截止独立 bundle，选择其末帧且全部明示源帧时间不能晚于截止。D 的直接入口交叉核对索引、源帧最晚曝光、局部 FLU 地图原点与钟域，并根据相机展示对应固定投影的掩码。静态与动态 splat 的来源由生产端提供证据。
- `t` 保留相对秒。纳秒跨 JS 边界用十进制字符串，旧格式整数在 Python 端无损转成字符串。生成时钟接受 B 的 `completed_clock_domain` 与旧 E 的 `completed_at_clock_domain`，也兼容 `completion_clock_domain`，值冲突会拒绝。接收时钟通过 `received_clock_domain` 另行表达。原片年龄依赖 `front_frame_id` 的捕获时间，AI layer 的明确观测截止优先于快照截止。
- 数据年龄对 `unix_epoch_ns` 使用本机 UTC；其他真实时钟可显式提供场景级 `clock_mapping: {"clock_domain": "...", "anchor_ns": "...", "unix_epoch_ns": "..."}`，表示单一偏移映射，漂移修正由提供方处理。仅合成场景允许 `clock_anchor: {"clock_domain": "...", "now_ns": "..."}`，该时钟随页面单调时间推进。其他情况显示未知。
- `geometry`、`ai_repair`、`ai_completion` 表达来源和处理方式，可接 C/F 的静态画面或视频结果。外部 v0.1 结果需要同快照的 `snapshot_id` 和清楚的 `generated`，可带 `rgb_path`、`video_path`、`observed_mask_path` 与生成时钟。B v1.0 结果另核对 `content_kind`、源帧和采集时钟，单图的第 0 帧 PNG 掩码可直接读取。B 多帧 PNG 序列的同步展示留待后续，目前显示未知。缺资源、未知格式或解码失败也显示未知。独立 PNG、MP4、WebM mask 保留 `white_observed` 或 `white_unknown`，视频可在独立控件检查。

## 测试及截图

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s cfsd/viewer/tests -v
node --test cfsd/viewer/tests/state.test.mjs
npm install --prefix "$DIY_RUN/browser" --no-audit --no-fund --no-package-lock playwright@1.62.1
NODE_PATH="$DIY_RUN/browser/node_modules" DIY_CHROMIUM=/usr/bin/chromium \
  DIY_ARTIFACTS="$DIY_RUN/screens" node cfsd/viewer/tests/browser.cjs
```

测试强制 Chromium 使用 SwiftShader 软件 WebGL2，禁止增强入口的外网请求，检查实际渲染、相机坐标、动态 SPZ、掩码像素和快照状态。缺省另测原版 HTML，拦截其 CDN URL 并提供相同版本的本地文件。追加 `DIY_DIRECT_CDN=1` 可独立测试原版的直连 CDN。可通过 `DIY_URL` 指定默认服务，`DIY_A_URL`、`DIY_B_URL`、`DIY_D_URL` 对应发布实物，命令见 [验收报告](../../reports/DIY-E/RESULT.md)。截图包括空缓存、三种视角、原始前视、视频掩码、AI 图层、离线历史及独立截止场景。
