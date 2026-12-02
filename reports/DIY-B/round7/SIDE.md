# v7.1 · KITTI 侧视车尾重影

## 锁定输入与归因

KITTI Odometry 04 复用 D 第五轮小片段，41 个建图曝光来自 51 对同步 CAM02 与 Velodyne。标定为 P2/Tr，位姿为官方 04.txt，以米制本地 FLU 输出。105 个源文件与 D 发布清单逐项相同，清单 SHA-256 为 `b03787c814552d4cebf7124bdf398f32409e5ea95675ef5316318a523aedb6f7`。Raw 0009 使用 B 的固定观测索引 `d6c0684354e2ee4b7bb3bb1a64e1a870dec5383997e394a2f90d52758d49cfba` 与 D 第七轮快照。D/E 用建图曝光和本页的受测原版 SPZ。C/A 评测端单独读取 KITTI 04 第五轮的逐帧留出记录及 Raw 0009 的 [分离评测包](HANDOFF.md#cam03-同期评测)。[D 第五轮固定资料](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/tree/9a07e49876101cbbf52f2f5ef5182085baa70940/reports/DIY-D/round5/road)

| KITTI 04 曝光 | 截止 ns | 原版静态 SPZ SHA-256 |
|---|---:|---|
| `kitti04-000000` | 0 | `69aeddb8a6e673d1b72e02d0cf8b0bab0fb2099af39469f055a26f634bf51405` |
| `kitti04-000025` | 2604383000 | `7634d3f187259fdbd5afd118a40c4b92dd1eafa765aecebdef9b5d3ac92361b1` |
| `kitti04-000050` | 5207869000 | `578b2ad001316aee04e72b3a7c48a673b44348cfc285da2924c6cf3c18e36a60` |

- 两段的 41 张映射 RGB 和 41 份 LiDAR 各自零重复，曝光严格递增。04 的相机、激光、位姿使用官方共同索引时刻。0009 的 CAM02 与 LiDAR、OXTS 最大偏差分别为 10.616 ms 和 11.275 ms，使用标定和同号位姿，无扫描内去畸变。
- 对路面和路缘、围墙等有 LiDAR 支持的图像角点做往返光流和米制重投影。04 和 0009 分别得到 3,704 和 3,664 条轨迹，重投影中位误差 0.84 px 和 1.83 px。将目标位姿错后两个建图时刻，误差升至 54.69 px 和 49.80 px。两段观测没有显示整体时间或位姿错配。
- 04 同一白色前车尾部的六处米制测量中心移动 66.91 m。末帧静态地图在 20、25、38 号历史曝光的车尾点附近分别匹配 360、381、373 个回波，末帧车尾另外匹配 336 个。0009 的蓝色停放车辆五处测量中心只相差 0.52 m，属于保留对照。原片像素框、逐帧标定、位姿、路径采样值及路面/墙参照见 [曝光清单](evidence/road-witness.json) 和 [地图近邻支持](evidence/map-support.json)。
- 用 E 固定 `ca6fdeb7ffe2ec30003b12b07c47306160c28bdf` 的常驻路径，测试路由关闭自车占位模型和交通模板。单独加载仅发出一条静态 SPZ 路径请求。连续切换与历史返回各只有一个可见 iframe，常驻缓存至多两份网格。两段的单独加载与切换末帧、历史返回与原中帧、恢复实时与单独末帧，三组均 **0 像素差**。目录中无编码视频或重复时间帧。结合源车尾证据，本云端代理样例的重影已存在于单份静态地图。

## 修复回归与同机位画面

按 D 固定 `e42156fbdf9e6289bc2487bb76687cdf4531e3c4` 原样复跑 04 与 0009 的车辆分层。用同一 04 末帧 `kitti04-000050`、同一车辆相对侧视 `eye [-3,4.5,10]` / `target [3,0.5,0]` 和同一绘制缓冲 `151×92`。两张截图由同一 E/Chromium SwiftShader 路径生成，图像为 435×265。修复后静态 SHA-256 `5a8d091f4f8bfe91e74246a211d6b555d72a7bcb00867cc60e6a0194861a4844`，当帧车辆图层 SHA-256 `d9e436e9a01f9c0c38c770c2f921c84c81ca1d62d55164e6c7aef5c2b0fc9904`。 [修复前](evidence/kitti04-before.png) · [修复后](evidence/kitti04-after.png) · [独立宽视角投影对照](evidence/kitti04-wide.png) · [机位、截图和 WebGL 记录](evidence/side.json)

| 近邻支持口径 | 修复前 | 修复后 |
|---|---:|---:|
| 04 末帧历史车尾回波匹配，2,962 个测量 | 1,777 | 57，均在静态层 |
| 04 末帧当前车辆回波匹配，394 个测量 | 394 | 394，来自当前车辆层 |
| 04 末帧路面和其余背景回波匹配，19,429 个测量 | 15,554 | 16,018 |
| 0009 末帧固定预算背景匹配，17,581 个测量 | 8,661 | 8,661 |
| 0009 末帧当前车辆回波匹配，155 个测量 | 0 | 139，来自当前车辆层 |

0009 固定预算三份静态 SPZ 均字节相同，包含清单中同一停放车辆的既有支持。04 的 57 个历史 ROI 残留仍记录在案，D 的车辆分层使用当前两段的有界规则。B 另做了五处历史测量的手工排除验证，在独立诊断 SPZ 中移除 1,402 点，0.20 m 历史车尾匹配由 1,114 降为 0，所选当帧车辆、路面、墙的既有支持逐项保持。这个局部诊断只覆盖固定测量窗口。 [D 04 复跑指标](evidence/d-repair-04.json) · [D 0009 复跑指标](evidence/d-repair-09.json) · [B 排除诊断](evidence/masked-witness.json)

## 复跑

在 B 检出根目录执行。环境需私有 CPU Python、NumPy、Pillow、SciPy、OpenCV、Playwright、Chromium 与 E 锁定的 Three/Spark 离线依赖。固定依赖使用只读归档，可以复用现成的 B 和 D 缓存。

```bash
export CUDA_VISIBLE_DEVICES= OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
w=$(mktemp -d)
mkdir "$w/D" "$w/E"
git fetch --no-tags origin e42156fbdf9e6289bc2487bb76687cdf4531e3c4 ca6fdeb7ffe2ec30003b12b07c47306160c28bdf
git archive e42156fbdf9e6289bc2487bb76687cdf4531e3c4 cfsd/geometry rv tools/export_web3d.py reports/DIY-D | tar -xC "$w/D"
git archive ca6fdeb7ffe2ec30003b12b07c47306160c28bdf cfsd/viewer viewer/viewer3d.html | tar -xC "$w/E"
(cd "$w/D" && python -B -m cfsd.geometry.road_clip "$w/raw04" "$w/before")
(cd "$w/D" && python -B -m cfsd.geometry.road_clip "$w/raw04" "$w/after" --split-lead-vehicle)
cmp "$w/before/raw-hashes.json" "$w/D/reports/DIY-D/round5/road/raw-hashes.json"
python -B -m cfsd.sensors.kitti_clip --output "$w/kitti"
python -B -m cfsd.sensors.timed_replay --input "$w/kitti/observed" --output "$w/feed"
PYTHONPATH="$w/D:$PWD" python -B -m cfsd.geometry.session_follow "$w/feed" "$w/raw-before" \
  --packed --warm-export --source-ready --voxel .075 --samples 7000 --points 48000 --checkpoint-every 20
(cd "$w/D" && python -B -m cfsd.geometry.round71_raw "$w/feed" "$w/kitti/observed" "$w/raw-after")
python -B reports/DIY-B/round7/road_witness.py "$w/raw04" "$w/before/raw-hashes.json" \
  "$w/kitti/observed" "$w/witness.json"
bash reports/DIY-B/round7/side_repro.sh "$w/E" "$w/before/live" 5207869000 "$w/before-view" "$E_NODE_MODULES" 18899
bash reports/DIY-B/round7/side_repro.sh "$w/E" "$w/after/live" 5207869000 "$w/after-view" "$E_NODE_MODULES" 18904 --single-only --current-layer
bash reports/DIY-B/round7/side_repro.sh "$w/E" "$w/raw-before" 1317042510149705771 "$w/raw-view" "$E_NODE_MODULES" 18902
(cd "$w/D" && python -B -m cfsd.geometry.round71_evidence "$w/before/live" "$w/after/live" "$w/audit04" 04)
(cd "$w/D" && python -B -m cfsd.geometry.round71_evidence "$w/raw-before" "$w/raw-after/fixed" "$w/audit09" 09 --observed "$w/kitti/observed")
```

G 原录像、快照 SHA 和机位仍待以同样口径核对。当前证据覆盖云端代理样例，G 录制链路的时间重复和硬件情况尚未实测。此页图像来自 KITTI Vision Benchmark Suite，Andreas Geiger、Philip Lenz、Christoph Stiller、Raquel Urtasun 等。衍生图包括稀疏回波投影、融合、车辆分层和不同视角渲染，遵循 CC BY-NC-SA 3.0。 [KITTI 数据](https://www.cvlibs.net/datasets/kitti/) · [许可](https://creativecommons.org/licenses/by-nc-sa/3.0/)
