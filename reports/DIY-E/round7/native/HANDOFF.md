# F 的 KITTI 0009 原生显示入口

D 的 v7.6 未训练 Velodyne 对照包已经打好。解压后打开 handoff-tesla.vkgs 或 handoff-side.vkgs，内含相同 SPZ 和 30 Hz 轨迹。[可下载工程](measured/kitti0009-velodyne-native.zip) · [2 秒实图](measured/tesla.png) · [独立 SR 接线与实测状态](SR.md)

在 E 仓库根目录运行。Python 3 只用标准库。将 `$Scene` 指向 D 命令在 F 本机实际导出的目录（含 timeline.json、static.spz 及被引用的 objects）。`$Viewer` 是 F 核验过的 NVIDIA vk_gaussian_splatting 可执行文件，`$Out` 是尚未创建的私有目录。保留地图的训练步数、checkpoint 哈希和生成命令。完成优化后用新的目录、实际步数和 `--stage trained` 再绑定。

```powershell
python cfsd/viewer/native/bind.py "$Scene" "$Out" --stage untrained
Get-FileHash "$Scene/static.spz", "$Out/replay.json" -Algorithm SHA256
& $Viewer --size 1280 720 --inputProject "$Out/handoff-tesla.vkgs"
& $Viewer --size 1280 720 --inputProject "$Out/handoff-side.vkgs"
```

两台环境都可先用同一份固定输入复跑。以下是 PowerShell，Git Bash 可用同样的 git 和 python 命令。D 检出在新的私有目录，E 工具从当前成果检出运行。

```powershell
git -c core.autocrlf=false clone --no-checkout --filter=blob:none --single-branch --branch exec/diy-d-geometry https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view.git D-readonly
git -C D-readonly sparse-checkout set reports/DIY-D/round7/geometry-fixed
git -c core.autocrlf=false -C D-readonly checkout --detach 94a4f88c50db2202fc04ac2d46a81b2b41d08d98
python cfsd/viewer/native/bind.py D-readonly/reports/DIY-D/round7/geometry-fixed kitti-native-control --stage reference-seed
```

预期为 82 个曝光工程及 2 个交接机位工程，静态 SPZ 为 `2360010c5c82a209eb8491a51c1ef109c6930ea07378515ceacf4f23a3b4a3b6`，replay.json 为 `756bb519ce3d943611b3188f4eac36b0061e83002828270e4ca6305bc351bc43`。这一份是 48,000 点历史 LiDAR 种子，无训练、无车辆层。F 首图的路径、训练状态、点数及哈希应来自 F 本机构建。KITTI 数据和衍生物按 CC BY-NC-SA 3.0 用于非商业研究。[B 的数据、许可和观测划分](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/51d306c9edbbcd811ca4d123d21ba2d20f81d299/reports/DIY-B/round7/HANDOFF.md)

每一份 .vkgs 是可独立打开的曝光快照。顶层 assets 只存一份逐字节相同的输入。每个非空当前车辆层创建一个额外实例，空层不送入样例加载器。若有 tracks.json，清单保存其哈希和原文件，原版的车辆模板实例化与运动向量仍需接入。两个视角按作者的地面高度、偏航角、垂直 60°、裁剪面 0.1–3000 m 生成。原始 SPZ 保持原坐标，每个实例只旋转 X −90° 一次。`replay.json` 给常驻渲染器提供相机、当前层、曝光时间、上一帧、投影抖动和切镜重置。连续测量须保持同一进程并按清单更新相机和层，逐个重新打开工程仅用于核查图像。目标分辨率以实际渲染区为准，进入全屏并记录真实色缓冲尺寸。

样例读取资产的实现、工程格式及作者机位可按固定源码核查。[样例 SPZ 入口](https://github.com/nvpro-samples/vk_gaussian_splatting/blob/d9253468591e03ede90ee519d81d500f444362ef/src/ply_loader_async.cpp#L303) · [工程读取器](https://github.com/nvpro-samples/vk_gaussian_splatting/blob/d9253468591e03ede90ee519d81d500f444362ef/src/vkgs_project_reader.cpp#L309)

## 对齐 D 和 F 的首图

D 已固定 Windows 主机上的 WSL2 建图流程。先执行 prepare、fuse、serve，首份原版导出为 `$WORK/site/scenes/fused`，训练步数为 0。train 和 finish 完成后另有 `$WORK/site/scenes/trained`。这两条是目标路径，交付时写入 F 机器上的实际路径。固定交接截图采用 1280×720、DPR 1、播放暂停、`t=2`。两个 handoff 工程使用时间插值的机位。不足两秒的导出取最后一帧。程序另写 `trajectory.json`，以 30 Hz 采样两个视角并包含各自末帧，`previous` 索引本文件。当前 SPZ 取同一时刻最近曝光，地面线性插值，旋转用四元数球面插值。独立曝光快照和连续回放使用各自的 previous 索引。[D 的固定建图命令和机位](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/4d9b287ee23a08561d85f5dc3312e82e33bf74a1/reports/DIY-D/round7/kitti0009/HANDOFF.md)

原版 Viewer 的 2.000 秒云端参照采用 D 的未训练 LiDAR 种子。使用未修改的作者 HTML 和车模、Chromium 的 SwiftShader。截图保留原版场景和车模，隐去 DOM 面板。实际 draw call 的相机与两份工程的 eye 最大分量差 1.07×10⁻¹⁴ m，方向最大分量差 4.72×10⁻¹⁶。[追车 PNG](reference/tesla.png) · [侧视 PNG](reference/side.png) · [原始读回和文件 SHA-256](reference/capture.json)

复跑截图可使用带 Playwright 的 Node、Chromium，以及作者干净检出。可选的最后一个参数为 CDN 目录镜像，含 three@0.180.0 和 @sparkjsdev/spark@2.4.0 的原文件。省略时从作者指定 CDN 读取。两端对照时将 SCENE 和 PACK 换成同一份 F 产物，使用新的截图目录。

```bash
DIY_CHROMIUM=/usr/bin/chromium node cfsd/viewer/native/reference.cjs "$UP" "$SCENE" "$PACK" "$NEW_SCREENSHOTS" "$VENDOR"
```
