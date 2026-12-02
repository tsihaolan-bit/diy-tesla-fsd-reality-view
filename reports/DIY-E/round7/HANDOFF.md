# Agent E 第七轮首份交接

在 E 成果分支运行，源码入口是 `cfsd/viewer/serve.py`、`static/resident.js` 和 `tests/render_ladder.cjs`。第六轮 KITTI Raw 0009 的六块 SPZ 保持固定。末块 SHA-256 为 `5dfd9fa29fa37d06864e92931e39e4c1882bcf1d376bae9b063bad237b7c2f1c`。Viewer 的同步页面支持 `renderer=resident`，回退入口为 `renderer=bundle`。场景使用纯 DIY 几何，保留真实原片和可选旁路图层的独立选择。地图中的空洞保留。完整 KITTI 源和 SPZ 留在私有产物目录。侧视复验交付少量缩略对照图。

## 准备输入

使用 B `d0ad529fd6d8197dbc41f46d19a01d067ea2a016` 的 `kitti-0009/rig`，D 引擎 `6713726fbb082ab544e92b2d177e1016c53b369d`，E 的第六轮转换器及 A 锁定的离线依赖包。可直接复用上轮缓存。云端实际路径中 `$K` 为 `/workspace/scratch/diy-e-r5-road/kitti-0009`，`$D_SESSION` 为 `/workspace/scratch/diy-e-r5-road/d-0009-e`，`$A_PACKAGE` 为 `/workspace/scratch/diy-e-r2/a-demo`。在 G 的个人机上将这三个变量指向本地私有目录。[从固定提交生成输入的命令](../round6/HANDOFF.md) · [输入及输出哈希](../round6/evidence/field-input-output.sha256)

```bash
python -B -m cfsd.viewer.serve --offline --port 18972 --a-package "$A_PACKAGE" \
  --live-export "$D_SESSION" --b-capture "$K/rig" --final-cutoff-ns 1317042510139874304
```

人工入口为 `http://127.0.0.1:18972/sync?live=1&quiet=1&renderer=resident&anchor=vehicle`。在 E 根目录的另一终端运行下面的命令。Node 需要 Playwright 和 Chromium。可用 `--chromium "/path/to/chrome"` 指定本机浏览器。Windows PowerShell 可以分别为三个路径传入带引号的实际值。

```bash
node cfsd/viewer/tests/render_ladder.cjs --hardware --out ../private-r7-4090
```

该命令逐字节核对六个 SPZ，对相同发布节奏依次运行 bundle 和 resident 两种路径。目标绘制缓冲依次为 640×360、1280×720、1920×1080、2560×1440。两条路径均启用 60 Hz 调度上限与持续相机移动。按 `--sizes 1280x720` 可单独复跑一档。每次清空浏览器进程，在 `--out` 输出每档 JSON 和通过硬件校验的末帧几何 PNG。JSON 记录 WebGL 实际 renderer、原片/快照 ID、释放地图及读回墙钟、实际绘制尺寸、变化像素、移动帧间隔和阶段样本。每秒取 nvidia-smi 整卡显存，包含桌面及其他进程。硬件标记须通过 RTX 4090 WebGL 和设备检查。每个通过的快照还检查 Chromium 实际接收的 SPZ 响应 SHA、源时间线的帧序号和车体矩阵。帧间隔是连续移动车位时两次实际渲染提交之间的墙钟间隔。CPU 对照命令如下。

```bash
node cfsd/viewer/tests/render_ladder.cjs --sizes 320x180 --out ../private-r7-cpu
```

失败轮保留错误和页面事件。查看 `/sync?live=1&quiet=1&renderer=bundle&anchor=vehicle` 可恢复逐 bundle iframe。常驻路径针对第六轮静态截止导出。动态对象容量或车体配置不兼容时自动恢复逐 bundle 加载。E 的首轮软件浏览器已验证 41 张真实原片、首中末截止、侧视、资源失败重试、断线和历史恢复。[软件读回](evidence/road.json)


v7.1 首份诊断提交为 `f0cd987f984ea52f0b6042cdc6881da372c08243`，定位旧图重影的证据提交为 `db5a4eeeae01849ff69207c891539bc8dbe88d66`。D 的分层交付和同机位首中末对照图已在 `bbdc45e3f3aa69bb1c9b721215f4af021bae5dbd` 发布。[地图与复跑命令](SIDE_GHOST.md)
