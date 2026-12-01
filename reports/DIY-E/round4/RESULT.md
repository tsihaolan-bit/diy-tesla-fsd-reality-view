# DIY-P0-E-004 · 首块即显、持续更新与可追溯回放

Agent E · 正式 v4.0 · 任务提交 `862e48756d7ab95f6a88c782d6da9b135b179ee4` · 开发基线 `2976b6f0720a0dbc564e8f1f6139c49e179834f7` · 成果分支 `exec/diy-e-viewer`。首个交付为 `1c03868fcab345db8121c1737a2211e72ec7505f`，最终验收代码为 `399105986194b3eb6a256b2adea80351ee6f3114`。报告提交运行 `git log -1 --format=%H -- reports/DIY-E/round4/RESULT.md` 查询。[首发命令](HANDOFF.md) · [首发浏览器事件](FIRST_EVENTS.json)

Viewer 可在 D 尚无文件时启动并等待，随后消费 D 原子发布的 `latest`，保留相机局部眼点和目标点。首绘及最终切视角事件要求当前 iframe 的 D 快照 ID、帧序号和 Spark RGB 像素读回一致。历史暂停时仍可接收新快照；鼠标选择或恢复实时决定何时换画面。原片和几何各自显示传感器、源时刻及截止；几何的源时间年龄与本页收到后经过的时间分别展示。

## 验收

| 项目 | 状态 | 实测 |
| --- | --- | --- |
| 先启动、首块与最终交互 | PASS | 空目录时无 renderer。D 发布后自动绘出；最后 D 截止绘出且在同一快照实际切视角才发 `final_snapshot_interaction_ready`。另测中间快照切视角不得提前标记整段就绪。 |
| 30 秒合成流 | PASS | D 的 300 批、593 张原片、7 个独立截止，重建 Web 索引与 D 发布版逐字节相同。E 使用隔离副本分阶段重放，首个几何改变 2,991 像素。跟随、侧视、俯视均有像素证据。A 另按源速率运行 B→D→E。 |
| D 原发布包完整离线验收 | PASS | 593/593 张原片解码、7/7 个几何截止读回实际像素，最后快照切侧视通过。导航后 4,605.6 ms 首绘，52,361.4 ms 整段就绪。[整段回执](evidence/dual-archive.json) |
| 追溯、姿态、前／左缺帧与弱网 | PASS | 比对两块间局部眼点及目标差小于 0.001 m。第 125 槽真实合成记录缺前图，选左图可见。另在测试副本第 137 批注入左原片缺失；第 136 批的几何继续可用。给轮询加 135 ms 延迟，用 Chromium 断开网络并恢复；暂停期间原片 RGBA 哈希和当前快照不变，恢复实时后追平。回拨 D 指针到旧发布时丢弃 1 次。 |
| B 新变体 | PASS | 320×240、前＋左、3 秒、60 个原片，B 以 1 倍速注入网络故障；D 收到 31 投递、提交 30、观察到 2 次前序缺失和 1 次重复。E 离线验证同一 D 缓存 60 张原片及 2 个几何。 |
| Open3D Redwood 公共室内样例 | PASS | 4 张 640×480 映射原片、4 次增量绘制、相机坐标标记、10 Hz 演示提示，0.025 m D 体素末块 16,609 点，与 D 同轮 SPZ 一致。第 00004 帧和测试位姿留在独立评测目录，随包点云未提取。 |
| C 同视角评测与可选 AI | PASS | 固定 D 几何侧投影 PNG 的哈希作为去歧义条件。浏览器实际解码基础、独立参考、支持、未知、CPU mock、修复和补全 7 层；切历史时自动关闭过期图层，关闭后俯视和 3D 仍可操作。实际 NF/Difix 模型未运行。 |
| 无外网、资源缺失和恢复 | PASS | 自动化仅允许本机 HTTP，实测零外部请求和页面异常；临时令 `static.spz` 返回 404，显示资源错误且无首绘事件。恢复资源并重新打开同一场景，首绘重新可证。 |
| KITTI 真实道路 | PASS，单帧 | CAM2 原片与稀疏 LiDAR 几何同屏并切侧视。17,107 个有深度像素，0.10 m 体素得到 9,770 个静态点，首绘 RGB 读回改变 5,098 像素。448,643 个像素无深度，保留未知。暂无原始时钟、世界位姿或连续道路片段。 |
| A 端到端和录屏 | PASS | 固定 A 工具运行公共室内和 30 秒合成。合成首块在最后一批输入前 24.407 秒已绘出。A 的 CDP+FFmpeg 同步回放录屏生成 15.917 秒 H.264，原片与位姿受数据条款约束，视频和截图仅在私有目录保留。 |
| 真实 Isaac、道路连续和本机硬件 | 未测 | 本轮在云端 CPU 完成，不需要等 Isaac。另列个人机项目。 |

[合成首块](evidence/first.png) · [暂停](evidence/history.png) · [断线](evidence/offline.png) · [前相机缺帧](evidence/missing-front.png) · [侧相机缺帧](evidence/missing-side.png) · [最终视角](evidence/final.png) · [C 图层](evidence/c-layer.png)

## 来源、许可和边界

- **公开室内样例** 为 Open3D 随包的 Augmented ICL-NUIM living-room1 渲染 RGB-D 片段。PrimeSense 针孔内参，与 RGB 像素配准的毫米光轴深度；位姿来自 `odometry.log` 的 camera-to-world（米）。原始曝光时间未提供，10 Hz 是回放安排。Open3D 代码为 MIT；随包媒体的再分发许可未确认。本分支只发布命令、哈希和事件，不提交原片、衍生图像或 MP4。[数据定义](https://github.com/isl-org/Open3D/blob/v0.19.0/cpp/open3d/data/Dataset.h#L1039-L1043) · [原数据说明](https://www.redwood-data.org/indoor/dataset.html) · [官方 ZIP](https://github.com/isl-org/open3d_downloads/releases/download/20220301-data/SampleRedwoodRGBDImages.zip)
- **真实道路** 取 KITTI Object Detection 000008，使用 MMDetection3D 固定示例中的校正 CAM2 RGB、Velodyne HDL-64E 点和 CAM2 投影标定。按 KITTI 的 CC BY-NC-SA 3.0 记录，仅本地使用媒体和稀疏深度，不在本分支发布这些文件。数据未提供时间戳或车体世界位姿；E 适配器用相机局部 FLU 参考，单位位姿只表达单帧局部原点，内部零时刻只用于索引。[KITTI 条款](https://www.cvlibs.net/datasets/kitti/eval_object.php?obj_benchmark=3d) · [固定示例](https://github.com/open-mmlab/mmdetection3d/tree/fe25f7a51d36e3702f961e198894580d83c4387b/demo/data/kitti) · [逐文件 SHA 和稀疏深度统计](evidence/road-input.json)
- **合成车辆回归** 共有 30 秒路线为 B 程序生成，64×40、前＋左、每路名义 10 Hz，提供合成车体位姿和注册深度。320×240 变体由 B 第四轮生成。C 独立评测相机数据分目录，只用于评测图层，未进入建图。项目代码和本轮合成贡献沿用 Apache-2.0；Three.js 0.180.0 和 Spark 2.4.0 为 MIT，Playwright 为 Apache-2.0。[组件许可](../../../cfsd/viewer/NOTICE)

## 实测时间、资源和保留范围

| 运行 | 收到快照到首次有效绘制样本数 | 中位数 ms | P95 ms |
| --- | ---: | ---: | ---: |
| 30 秒合成流，阶段回放、网络故障和历史暂停 | 6 | 11,543.7 | 21,695.9 |
| 室内四帧增量 | 4 | 6,019.0 | 8,141.0 |
| KITTI 单帧 | 1 | 5,867.8 | 5,867.8 |

同一 CPU 主机 Chromium 156.0.8078.79、SwiftShader 软件 WebGL2，E 测试 1120×785、DPR .35。浏览器收到响应的 `performance.now()` 与首次正像素读回的同一单调钟相减，P95 用 nearest-rank。采集和截止保持源时钟，实际画面探测用 177×109 默认帧缓冲。排序、读回与 UI 操作影响延迟，合成样本中不计被暂停留在历史里且未显示的快照。A 端到端使用主机 `CLOCK_MONOTONIC`，另计启动、解包和输入。合成 A 首绘 16,396.9 ms、最终切侧视 3,236.5 ms；其输入到达跨度 29,892.4 ms。室内 A 首绘 12,709.5 ms，切侧视 5,912.7 ms。

浏览器保留最多 2 个 renderer、2,048 条事件，D 大小变化时以最新已确认版本追平；已发布历史仍可选。E 接收目录上限为 64 几何和 12,000 媒体资产，读取 D 原片索引时最多 1,200 批。E 服务器峰值 RSS 合成 43,440 KiB，室内 26,256 KiB，C 评测 45,812 KiB。D 320×240 变体峰值 50,444 KiB。浏览器测试外层 `RUSAGE_CHILDREN` 单进程最高值合成 147,852 KiB，室内 142,376 KiB；此项未相加 Chromium 各子进程。[合成事件](evidence/synthetic-live.json) · [室内事件](evidence/redwood.json) · [道路事件](evidence/road-viewer.json) · [进程峰值](evidence/server-peaks.log)

## 联调版本与哈希

| 实际使用 | 固定提交 | 数据或输出 SHA-256 |
| --- | --- | --- |
| B 公共室内和变体 | `da100b3c4061b4b0243e6bc591fb2bfeae9fbf01` | Redwood ZIP `4f161ba04d81cbe628fc69dac20552749f1b255b0090fe51c766e5d02355937b`；B 本地 Rig 观测文件 `dc3877e483ba8bc0941c50f66c10dbbe369b9b2e438516b7d67cffd5a93a121b`；变体观测索引 `ec2acca6683b9e3e1783f2e339b03a28fc568957ea8d427a80838b440fd51b6e`。 |
| B 共有合成源 | `042d50156d5b685d25966286765bb8a2873ae8ba` | 父录制 SHA256SUMS `1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad`。 |
| D 首块 | `5fa74a304acedd5af5ceb2c9d0309c741d079e75` | 首块 SPZ `661bee10cd9c821f256fa8fe09f4b2637a5ff50a729c7e1fede3534a8254a608`。 |
| D 整段、变体和室内 | `685d9c4a5a62f5afe32a7f6100243125cf38eb51` | 合成 D 发布及本地增量 Web 索引均为 `7860faa0edab9f5b1a81cfd6f38363ea8fb017770462ed3e3bb69ab99b055f20`，室内末块 SPZ `dadbe93f40cf99098708bfb8c73b3f99bf2b43b26803471fb0471c7e1fb217f3`。 |
| C 可视化与 D 双相机对照 | C `1fe2ffc2ee6472f1af07198dfe78fbbaf176c6f9` · D `685d9c4a5a62f5afe32a7f6100243125cf38eb51` | 同父合成路线；C 的图层索引 `deab50c95193d6ec53c3a6ae85763e0ed3eccbad43dd2b73ebe553fcb1fe1944`，对应 D 的第 125 槽侧投影 `fd48198d2e87a0d851d4cfac249f6a9b1daa9e194f3fde8248320e9d908525f1`。 |
| A 端到端和录屏 | A `1ce384c3cbfc5179bbb053736fd99b7524f96c5c` · E `9def0aef4e82a1ec6a926d1908b94a0f238b7208` | A 室内用同一官方 ZIP，Web 索引 `93ed28cd1208af5c8fd56f2e9fad728ecbb685a50740cf1d838ff844ced47026`；A 合成使用同一父录制，其输入前缀 `bcbb488828ab698e675f06ea8878f33ce588e97c0ddb67a55960e0d9c3b45e1a`，Web 索引 `78d2b7785b1372731956c9c1f76e2f725578e0bf7acc865364fe3521291a70f5`。 |
| 道路 E 适配 | B `da100b3c4061b4b0243e6bc591fb2bfeae9fbf01` · D `685d9c4a5a62f5afe32a7f6100243125cf38eb51` | B 稀疏光轴深度 `55d4e32227f66492f3e0445e08cf4d4651142d887aa0bc87556ab73472d47b00`，D 单帧 SPZ `12503fc9dec3ac9126a5cfbca2c4ea4b7d98245ecc76f97ebe7e18259b939dd0`。 |

[输入与产物哈希](evidence/input-output.sha256) · [C 评测事件](evidence/c-review.json) · [A 室内回执](evidence/a-redwood-live.json) · [A 合成回执](evidence/a-synthetic-live.json) · [A 录屏核验](evidence/a-video.json)

## 复跑

在私有目录按表中固定提交取 B、C、D、A，E 在自己的成果分支运行。A 的锁定离线 vendor 包和 B 共有合成源可复用 [第三轮交接](../round3/HANDOFF.md)。下面的 `$V/D-next`、`$V/B-next`、`$V/C-next` 是各组只读检出，`$V` 内其余路径均为私有新输出。

```bash
export V=/workspace/scratch/diy-e-r4
export R=/workspace/scratch/diy-e-r2
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=
curl -fLsS --max-filesize 5000000 -o "$V/redwood.zip" \
  https://github.com/isl-org/open3d_downloads/releases/download/20220301-data/SampleRedwoodRGBDImages.zip
(cd "$V/B-next" && python3 -B -m cfsd.sensors.public_capture redwood --archive "$V/redwood.zip" --output "$V/redwood-next")
(cd "$V/D-next" && python3 -B -m cfsd.geometry.session_replay "$V/redwood-next/rig" "$V/redwood-live" --voxel .025 --every 1)
(cd "$V/D-next" && python3 -B -m cfsd.geometry.session_replay "$R/full-admitted" "$V/syn-live-full" --cameras front left)
(cd "$V/C-next" && PYTHONPATH="$V/D-next:$PWD" python3 -B -m cfsd.enhance.paired_session "$R/full-admitted" \
  "$V/c-paired" --voxel .12 --cameras front left)
```

从 E 根目录启动所选缓存或实时目录；目录未发布前会等待。

```bash
python3 -B -m cfsd.viewer.serve --offline --port 18844 \
  --live-export "$V/syn-live-full" --a-package "$R/a-demo" --final-cutoff-ns 1800000028907000123
# 另开终端验证已完成整段，或在同一路径追加 D 的发布
DIY_R4_URL=http://127.0.0.1:18844 DIY_R4_CASE=ready DIY_R4_OUT="$V/verify-full" node cfsd/viewer/tests/round4.cjs
```

浏览器访问 `/sync?live=1&dpr=.35`。增量回归在一次性 D 会话副本运行，移开副本的 `latest` 后启动 E。室内用 `DIY_R4_CASE=indoor DIY_R4_ROOT="$COPY" DIY_R4_STEPS=0,1,2,3`。30 秒用 `DIY_R4_CASE=stream DIY_R4_ROOT="$COPY" DIY_R4_STEPS=0,49,124,125,136,137,179,182,299`，在副本的 `versions/00137/batch.json` 将 `trajectory.originals` 中 left 的 `available` 改为 false。两项均需设置 `DIY_R4_URL`，可设 `DIY_R4_OUT` 保存事件和截图。C 用 `--live-export "$V/c-paired/session" --c-review "$V/C-next/reports/DIY-C/round4/viewer"` 和 `DIY_R4_CASE=review`；断开 SPZ 后恢复用 `DIY_R4_CASE=restart`。

```bash
# B 变体与故障注入，最后两个命令在两个终端运行
(cd "$V/B-next" && python3 -B -m cfsd.sensors.round4_capture --resolution 320x240 --layout front-side \
  --profile short --output "$V/variant" --evaluation "$V/variant-holdout")
(cd "$V/B-next" && PYTHONPATH="$V/D-next:$PWD" python3 -B reports/DIY-B/round4/watch_d.py "$V/variant-feed" "$V/variant-live")
(cd "$V/B-next" && python3 -B -m cfsd.sensors.timed_replay --input "$V/variant" --output "$V/variant-feed" --case network-faults --rate 1)
# E 根目录，KITTI 单帧
mkdir -p "$V/road-assets"
for asset in 000008.bin 000008.png 000008.pkl; do
  curl -fLsS --max-filesize 1500000 "https://raw.githubusercontent.com/open-mmlab/mmdetection3d/fe25f7a51d36e3702f961e198894580d83c4387b/demo/data/kitti/$asset" -o "$V/road-assets/$asset"
done
(cd "$V/B-next" && python3 -B -m cfsd.sensors.road_probe --input-dir "$V/road-assets" --output "$V/road-b")
PYTHONPATH="$V/B-next:$PWD" python3 -B -m cfsd.viewer.tests.road_packet "$V/road-assets" "$V/road-b" "$V/road-packet-fixed"
(cd "$V/D-next" && python3 -B -m cfsd.geometry.session "$V/road-live-fixed" "$V/road-packet-fixed/packet.json" --voxel .10)
```

录屏用 A 固定 Git 检出，相关结果目录不得放在源码树或公开仓库下。

```bash
python3 -B -m cfsd.repro.demo run --sample redwood --input "$V/redwood.zip" --root "$V/a-demo-live" \
  --a-package "$R/a-demo" --git-store "$R/peers.git" --fetch --algorithm live --pace source \
  --b-sha da100b3c4061b4b0243e6bc591fb2bfeae9fbf01 --d-sha 685d9c4a5a62f5afe32a7f6100243125cf38eb51 \
  --e-sha 9def0aef4e82a1ec6a926d1908b94a0f238b7208
python3 -B -m cfsd.repro.e2e_video --matrix "$V/a-demo-live" --case redwood-01 --mode sync --out "$V/a-video"
```

A 合成复跑将 `--sample redwood --input "$V/redwood.zip"` 改为 `--sample synthetic --input "$R/full" --seconds 30 --cameras front left`，并固定 B `042d50156d5b685d25966286765bb8a2873ae8ba` 和独立输出目录。

## 失败、限制与个人机项目

- 故障注入 `DIY_R4_CASE=restart node cfsd/viewer/tests/round4.cjs` 得到 `Error: Failed to fetch "http://127.0.0.1:18844/bundles/0/static.spz": 404 Not Found`。恢复 SPZ 后重启浏览器会话，首绘重新通过。[重启事件](evidence/restart.json)
- 第一版 KITTI 适配用 `python3 -B -m cfsd.geometry.session "$V/road-live" "$V/road-packet/packet.json" --voxel .10` 返回 `ValueError: invalid pinhole K`。标定旋转的舍入使矩阵下三角残留约 5.18e-7 像素；校验残差后将下三角置为严格针孔形式，并使用新输出重跑通过。
- 最早的实时版在部分索引切视角时可能提前发出 `sequence_interaction_ready`。现在要求先收到最终截止并完成其真实切视角。D 归档初跑一处跟随、侧视都未确认，`DIY_R4_URL=http://127.0.0.1:18844 DIY_R4_CASE=ready node cfsd/viewer/tests/round4.cjs` 返回 `AssertionError [ERR_ASSERTION]: assert(trace.ready)`。串行化离线验证与实时追帧、补上俯视后复跑通过 7/7。[初次原始错误](evidence/archive-first-failure.log) · [初次事件](evidence/archive-first-failure.json)
- 实际连续道路采集需要一段带帧级曝光时间、标定和位姿的授权数据。单帧 KITTI 未验证运动、长期动态残影和跨帧对齐。
- 个人机请用授权 Isaac 路线录前向 640×480 RGB-D、CameraInfo、ROS 2 `/clock`、车体位姿与外参，先截 5 秒再同源查 30 秒。核对 RGB/深度注册、回放中暂停／跳帧的源时钟和采集墙钟，以及真实前向/侧相机缺帧是否始终保留原片身份。若使用 Isaac 真值位姿，在来源中声明。用本 Viewer 比较个人机初绘 P50/P95 和最终切视角；云端结果使用 SwiftShader。
- Python 17 项、Node 状态机 9 项通过。冻结校验 251 文件、零异常。提交限定 `cfsd/viewer/` 和 `reports/DIY-E/round4/`，无合并。[回归与冻结日志](evidence/regression.log) · [完整文件清单](FILES.txt) · [证据 SHA-256](evidence/SHA256SUMS)
