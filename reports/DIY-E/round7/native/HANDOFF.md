# F 的 KITTI 0009 原生显示入口

在 E 仓库根目录运行。Python 3 只用标准库。将 `$Scene` 指向 D 命令在 F 本机实际导出的目录（含 timeline.json、static.spz 及被引用的 objects）；`$Viewer` 是 F 核验过的 NVIDIA vk_gaussian_splatting 可执行文件，`$Out` 是尚未创建的私有目录。保留地图的训练步数、checkpoint 哈希和生成命令；完成优化后用新的目录、实际步数和 `--stage trained` 再绑定。

```powershell
python cfsd/viewer/native/bind.py "$Scene" "$Out" --stage untrained
Get-FileHash "$Scene/static.spz", "$Out/replay.json" -Algorithm SHA256
& $Viewer --size 1920 1080 --inputProject "$Out/tesla-00000.vkgs"
& $Viewer --size 1920 1080 --inputProject "$Out/side-00000.vkgs"
```

两台环境都可先用同一份固定输入复跑。以下是 PowerShell，Git Bash 可用同样的 git 和 python 命令。D 检出在新的私有目录，E 工具从当前成果检出运行。

```powershell
git clone --no-checkout --filter=blob:none --single-branch --branch exec/diy-d-geometry https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view.git D-readonly
git -C D-readonly sparse-checkout set reports/DIY-D/round7/geometry-fixed
git -C D-readonly checkout --detach 94a4f88c50db2202fc04ac2d46a81b2b41d08d98
python cfsd/viewer/native/bind.py D-readonly/reports/DIY-D/round7/geometry-fixed kitti-native-control --stage reference-seed
```

预期为 82 个工程，静态 SPZ 为 `2360010c5c82a209eb8491a51c1ef109c6930ea07378515ceacf4f23a3b4a3b6`，replay.json 为 `3f1d6f0d2504a8266995c09f89be9d467ace6d9caba825d56c7daa9e2477863d`。这一份是 48,000 点历史 LiDAR 种子，无训练、无车辆层。F 首图的路径、训练状态、点数及哈希应来自 F 本机构建。KITTI 数据和衍生物按 CC BY-NC-SA 3.0 用于非商业研究。[B 的数据、许可和观测划分](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/51d306c9edbbcd811ca4d123d21ba2d20f81d299/reports/DIY-B/round7/HANDOFF.md)

每一份 .vkgs 是可独立打开的曝光快照。顶层 assets 只存一份逐字节相同的输入。每个非空当前车辆层创建一个额外实例，空层不送入样例加载器。若有 tracks.json，清单保存其哈希和原文件，原版的车辆模板实例化与运动向量仍需接入。两个视角按作者的地面高度、偏航角、垂直 60°、裁剪面 0.1–3000 m 生成。原始 SPZ 保持原坐标，每个实例只旋转 X −90° 一次。`replay.json` 给常驻渲染器提供相机、当前层、曝光时间、上一帧、投影抖动和切镜重置。连续测量须保持同一进程并按清单更新相机和层，逐个重新打开工程仅用于核查图像。目标分辨率以实际渲染区为准，进入全屏并记录真实色缓冲尺寸。

样例读取资产的实现、工程格式及作者机位可按固定源码核查。[样例 SPZ 入口](https://github.com/nvpro-samples/vk_gaussian_splatting/blob/d9253468591e03ede90ee519d81d500f444362ef/src/ply_loader_async.cpp#L303) · [工程读取器](https://github.com/nvpro-samples/vk_gaussian_splatting/blob/d9253468591e03ede90ee519d81d500f444362ef/src/vkgs_project_reader.cpp#L309)
