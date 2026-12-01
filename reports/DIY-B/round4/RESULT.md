# DIY-P0-B-004 · 公开传感器接入与顺序回放

Agent B，任务 v4.0，开发基线 `b256848ae462e9924ffaca8363f22aff8759d51a`，成果分支 `exec/diy-b-sensors`。任务提交 `4bcc87769bec2752ae582447bec40e9e0b6f67ea`。首批 Redwood 发布为 `198efd3f635885899b799ca370535829a9cd9f1e`，正式来源更正与回放器发布为 `da100b3c4061b4b0243e6bc591fb2bfeae9fbf01`。 [任务单](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/4bcc87769bec2752ae582447bec40e9e0b6f67ea/tasks/TASK.md) · [首批入口](HANDOFF.md)

## 验收

| 项目 | 状态 | CPU 实测 |
| --- | --- | --- |
| 公开室内小样入 Rig，D 建图，E 展示，A 原片像素验证 | PASS | 640×480，0–3 四帧建图，0.025 m 体素得到 13,071 个首块点、16,609 个最终点，与 MAINLINE 16,608 的参考差 1 点。A 验证首帧原片像素、可见采集标签和侧视切换。 |
| 室内第 4 帧只交 C 评测 | PASS | C 直接读独立留出目录，D 建图截止为 300 ms，C 留出时间为 400 ms。307,200 像素中 15,996 有几何支持，支持与有效留出深度交集 15,458，交集绝对轴向误差中位数 7.42 mm、P95 35.35 mm。 |
| KITTI 真实道路单帧稀疏投影 | PASS | 1 帧 CAM2 与 Velodyne。17,238 个点中 17,209 投影入图，保留 17,107 个像素，去除 102 个同像素远点，448,643 个未测量像素保留为零。 |
| 10–30 秒真实道路或移动机器人连续短片 | FAIL | KITTI Raw 录段和标定入口返回 403。可下载的单帧没有连续位姿、曝光时钟或相邻帧。TUM Pioneer 两个官方域名亦返回 403。 |
| 合成原生三种分辨率、前视/前加侧、第三个留出机位 | PASS | 64×40 前加侧，320×240 与 640×480 前视。每档短回归 30 时隙、长录段 300 时隙。长录段每档另有 300 帧评测相机 RGB-D，评测相机有独立位姿和曝光偏移。 |
| 30 秒从 B 到 D、E、A 的实时链路 | PASS | 64×40 双相机 300 批、600 张映射曝光，D 接收 300 批并发布 7 个几何截止，末批 31,757 个点。E 在 B 开始前处于等待，首绘和最后侧视均做可见像素检验，最后一张原片与 B 像素逐字节相同。 |
| 缺前视、暂停恢复、延迟/乱序/重复 | PASS | 3 秒四组复验。缺前视 7 批均保留左视。暂停组实测最大接收间隔 499.74 ms，恢复后源时间不变。网络注入投递 31 次，D 对两包返回重试并随前序恢复，1 个重复包只确认一次。 |
| 合成 ROS 2 bag 协议 | PASS | 有效 bag 43 条 CDR 消息，缺前视包 40 条消息并定位 200 ms 缺口。验证 TF、静态外参、米制射线深度、毫米光轴深度、暂停、迟到深度、模拟时钟重置和注入采集墙钟。 |
| 本人电脑真实 Isaac ROS Bridge 与实际墙钟 | 未测 | 本轮用云 CPU 合成 bag，个人电脑复验条目见末节。 |

## 公开数据、来源和坐标

- **室内 Redwood**。Open3D 源码将这五帧归到 Redwood living-room1，原数据作者说明该场景为 Augmented ICL-NUIM 渲染室内序列。PrimeSense 是包内模拟针孔内参。原深度 PNG 为毫米光轴 Z，Rig 统一导出为米，像素中心取整数。配对来自 `rgbd.match`，相机到世界来自 `odometry.log`，原矩阵文本与校验文件保存在各自分区。导入为文本精度范围内的旋转正交化，观察侧最大调整见 `pose_normalization.json`。Rig 以相机中心作为参考原点，通过 `T_flu_source_world` 与平移恢复源世界。10 Hz 只给演示时序，原始曝光和采集墙钟为空。Open3D 代码采用 MIT，样例 ZIP 无媒体许可文件，发布的是命令和校验和。使用数据请引用 Choi、Zhou、Koltun 的 CVPR 2015 论文。 [Open3D 源码](https://github.com/isl-org/Open3D/blob/v0.19.0/cpp/open3d/data/Dataset.h#L1039-L1043) · [原数据](https://www.redwood-data.org/indoor/dataset.html) · [原作者引用与代码许可](https://redwood-data.org/indoor/pipeline.html)
- **道路 KITTI**。校准后的 CAM2 彩色图与 Velodyne HDL-64E，使用 MMDetection3D 固定提交的 KITTI Object Detection 示例 000008。标定来自样例的 `lidar2img` 与 `lidar2cam`，以最小正光轴 Z 投影到同一像素，距离为 2.612–76.580 m。连续 Raw 的位姿可来自 OXTS GPS/IMU，本帧没有这个字段。KITTI 数据按 CC BY-NC-SA 3.0 登记，样例和产物均留于私有目录。 [KITTI 条款](https://www.cvlibs.net/datasets/kitti/) · [Raw 传感器与位姿](https://www.cvlibs.net/datasets/kitti/raw_data.php) · [实际使用的单帧](https://github.com/open-mmlab/mmdetection3d/tree/fe25f7a51d36e3702f961e198894580d83c4387b/demo/data/kitti)
- **程序合成**。新原生像素由同一转弯路线按内参逐像素投射，分辨率改变时重新生成 RGB 与深度。程序生成的 ego 位姿乘静态外参得到对应相机原点。左视偏移 7 ms，评测相机偏移 12 ms，含独立的姿态和安装平移。合成源时间、同机单调接收时钟与接收 Unix 时间分别保留。回放只在到时后发布该 chunk，在其目录重命名完成后追加接收记录。D 读取发布目录，E 的 RGB sidecar 由到达的批次增量维护。

先行版本曾给 Redwood 标了 `nature=real`，查到原作者数据定义后更正为 `synthetic`，几何来源仍为独立公开数据。早期人工检查 ZIP 时额外预览了 `trajectory.log` 文本，正式导入和联调用 `odometry.log`。随包 TSDF 点云未解包或使用。 [更正与回放发布](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/commit/da100b3c4061b4b0243e6bc591fb2bfeae9fbf01)

## 联调锁定与输入输出

| 组 | 本次实际执行的提交 | 交接 |
| --- | --- | --- |
| B | `da100b3c4061b4b0243e6bc591fb2bfeae9fbf01` | Redwood 规范化、合成、时序发布器及 bag 生成。报告目录另附验证脚本。 |
| D | `685d9c4a5a62f5afe32a7f6100243125cf38eb51` | Redwood 逐帧 build/export，与 B 的 `diy-d-batch/1` 会话联调、乱序补发和去重。 |
| E | `2976b6f0720a0dbc564e8f1f6139c49e179834f7`（室内），`1c03868fcab345db8121c1737a2211e72ec7505f`（实时） | 用 D 冻结快照与 B 到达的原片运行 Chromium SwiftShader 软件 WebGL。 |
| A | `a76186ec7860c16de841eff51c913baefe1cc967` | 室内直接跑 A 的 `e2e_browser`，实时使用 A 的事件、相机切换与浏览器离线探针。 |
| C | `1fe2ffc2ee6472f1af07198dfe78fbbaf176c6f9` | 从 B 独立留出读取第 4 帧，用 C 的 `observed_view.evaluate` 对 D 冻结地图打分。 |

| 资产 | SHA-256 |
| --- | --- |
| Redwood 官方 ZIP | `4f161ba04d81cbe628fc69dac20552749f1b255b0090fe51c766e5d02355937b`，MD5 `43971c5f690c9cfc52dda8c96a0140ee` |
| Redwood 建图清单索引、Rig 清单索引 | `b322fb913d1df545d1ce80cf4002eabcaaadb30cb44960cfb0f5a90e3223baf6`、`57f31465b8c713f7880d7a9e979d62ebc89f9347ead7a71ed3c1616c13247831` |
| 下游直接读取的 Redwood `observations.json` | `dc3877e483ba8bc0941c50f66c10dbbe369b9b2e438516b7d67cffd5a93a121b` |
| Redwood 留出清单索引、D 最终 SPZ、C 评分 | `61ff2cb68e319b87a0368fd74704ed3fa9ecb451191e9c48faa4d05ac29c1428`、`dadbe93f40cf99098708bfb8c73b3f99bf2b43b26803471fb0471c7e1fb217f3`、`4247ff1a7e91b659b5dd3d63f72a24f4221081b0d9bd17c32a78be0e52f703d7` |
| 合成 64×40 整段映射、独立评测索引 | `51cda24d6318fbd17dbc1557b3dd63450fd48525e03ede4312f2504306d71034`、`bf173d10edb125d851e9d0a799b7f8acb02679472d04b1c197dcef957a1c58d6` |
| 同一合成段 D 索引、首/末 SPZ | `6687b6402b40d558fcc74c2e3eb16e6f2952fd9aca1882c9b939a14803a6693c`、`be7136e643d6fa2ea3e336abe90e6f8b6a410ceffadd942c3f4c9a0d9333d761`、`cd5d19e3b99e641b8609c2e2ca05d1561195dacea8cfbf5f09f64945feb55a13` |
| KITTI 三输入与稀疏深度 | [逐文件哈希](logs/road_probe.json) |
| 合成三分辨率、接收日志、Isaac 输入及包封签 | [原生生成](logs/native_profiles.json) · [带时钟的接收记录与哈希](logs/timed_replay.json) · [合成 bag 及 episode](logs/isaac_cpu.json) |

30 秒 64×40 实时端到端录得 B 发布用时 30.001 s，同机发布迟到 P95 为 5.49 ms，D 首块 215 ms，逐批 D 与增量 sidecar 进程峰值 RSS 49,896 KiB。A 探针测到 E 首绘 2.55 s、最终侧视切换 1.21 s、从 B 开始到末次切换完成 34.74 s，SwiftShader 像素差分别为 1,575 和 4,435。E 接受最终序号 299，丢弃 0 次。浏览器 0 个外部请求、资源失败或页面错误。独立 D 短组和 30 秒组的峰值及回放迟到分位数见日志。320×240 与 640×480 的 30 秒前视已生成并按原速各投递 300 批，下游实时浏览器链路采用 64×40。 [室内浏览器探针](logs/redwood_a.json) · [实时浏览器探针](logs/live_a.json) · [实时 B/D/E 摘要](logs/live_bde.json) · [交付脚本第二次实跑](logs/live_a_repro.json)

合成 ROS 2 bag 中 400 ms 接收间隔内仿真时钟增量为 0，采集墙钟跨度 3 s 是注入值。前视掉帧包重建出 3 批，有效包 4 批。45 ms 超限深度被剔除，对应 RGB 保留。重置和深度单位冲突两条负例退出 1，原始报错分别为 `Source /clock reset: 1307000123 -> 1000000122 at receipt 1800000001000000123. Record a new episode.` 与 `Depth encoding and declared unit differ`。A 读取 `episode.json`、`mapping_batches.json` 与 `--verify` 的机器可读输出。 [合成原始日志](logs/isaac_cpu.json)

## 复跑

在 Agent B 成果根目录执行，Python 3.12.14、NumPy 2.3.5、Pillow 13.0.0，ROS 2 合成 SQLite 路径用私有环境 rosbags 0.11.3。正式浏览器链使用已有私有依赖 Three.js 0.180.0、Spark 2.4.0 与 Chromium 156.0.8078.79。

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=
w=$(mktemp -d)
python -B -m cfsd.sensors.public_capture redwood --output "$w/redwood"
python -B -m cfsd.sensors.road_probe --output "$w/road"
bash reports/DIY-B/round4/repro_live.sh "$w/live" /private/e/node_modules
```

完整的逐批原始文件由上述命令写入私有目录。要只复跑故障回归或更换分辨率，执行以下命令。参数 `--profile full` 生成 30 秒，`--layout front` 用于前视。

```bash
python -B -m cfsd.sensors.round4_capture --resolution 64x40 --layout front-side --profile short \
  --output "$w/input" --evaluation "$w/holdout"
for case in normal missing-front pause-resume network-faults; do
  python -B -m cfsd.sensors.timed_replay --input "$w/input" --case "$case" --output "$w/$case"
done
python -m venv "$w/bag-env"
cpu="$w/bag-env/bin/python"
"$cpu" -m pip install -r cfsd/sensors/requirements-bag.txt
"$cpu" -B -m cfsd.sensors.capture_sequence --variant short --output "$w/r2"
"$cpu" -B -m cfsd.sensors.isaac_protocol --input "$w/r2" --case missing-front --output "$w/bag"
"$cpu" -B -m cfsd.sensors.isaac_convert --format bag --seconds 5 --input "$w/bag" --output "$w/episode"
"$cpu" -B -m cfsd.sensors.isaac_convert --verify "$w/episode"
"$cpu" -B -m unittest discover -s cfsd/sensors/tests -v
```

运行联调脚本后的室内 D/C 复跑如下。D 只接收 Rig 路径，C 读 D 的冻结地图和独立评测目录。

```bash
mkdir "$w/indoor-d" "$w/C"
PYTHONPATH="$w/live/D:$PWD" python -B -m cfsd.geometry build \
  "$w/redwood/rig/observations.json" "$w/indoor-d/build" --voxel .025
PYTHONPATH="$w/live/D:$PWD" python -B -m cfsd.geometry export "$w/indoor-d/build" "$w/indoor-d/web"
c=1fe2ffc2ee6472f1af07198dfe78fbbaf176c6f9
git --git-dir="$w/live/peer.git" fetch --depth=1 --no-tags \
  https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view.git "$c"
git --git-dir="$w/live/peer.git" archive "$c" cfsd/enhance | tar -x -C "$w/C"
PYTHONPATH="$w/C:$w/live/D:$PWD" python -B reports/DIY-B/round4/score_redwood.py \
  "$w/indoor-d/build/s00003" "$w/redwood/evaluation" "$w/score"
```

[D 交接](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/685d9c4a5a62f5afe32a7f6100243125cf38eb51/reports/DIY-D/round4/HANDOFF.md) · [E 交接](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/1c03868fcab345db8121c1737a2211e72ec7505f/reports/DIY-E/round4/HANDOFF.md)

真实道路入口复跑失败命令与原始错误如下。未下载 KITTI 全库或 TUM 完整序列。项目方的 ESTS TurtleBot4 公开仓库仅提供 README 与许可或 README，未能定位装有 RGB-D、LiDAR 和连续轮式里程计的可访问小包。 [完整网络日志](logs/road_access.txt) · [ESTS 原始仓库](https://github.com/Pr-mabouzahir/ESTS-ROS-Dataset) · [TUM 官方短片目录](https://webshare.cvg.cit.tum.de/g/rgbd/dataset/)

```text
$ curl -fsSIL --max-time 12 https://s3.eu-central-1.amazonaws.com/avg-kitti/raw_data/2011_09_26_drive_0001/2011_09_26_drive_0001_sync.zip
curl: (22) The requested URL returned error: 403
HTTP/1.1 403 Forbidden
```

## 个人电脑仍需复验

1. 用第三轮录包命令在 Isaac ROS Bridge 采同一 30 秒的 640×480、10 Hz 录包并转前 5 秒及全段。核对 RGB 与 CameraInfo 同一曝光、`/tf_static` 相机外参、`map → ego` 动态 TF 时效、32FC1 米制光轴深度或明确的米制射线深度。提交两个 `--verify` 输出以及 `episode.json` 的首末曝光、丢帧表、源钟与 Unix 墙钟起止。 [录包与转换命令](../round3/HANDOFF.md)
2. 在同一路线刻意暂停并恢复一次，另录一次模拟时钟重置。验证暂停段保留真实墙钟间隔、重置旧段被拒并能开始新 episode，再用 `repro_live.sh` 中相同的 E/A 检查方法查看实录的最终原片和侧视。
3. 若个人网络可取合规道路或机器人短片，只取授权的 10–30 秒并提供 RGB、注册深度或 LiDAR、相机标定、源时间和连续米制位姿来源。用逐帧哈希交接，先量化孔洞和遮挡，再接 D/E。

历史回归 **34/34**，冻结底座 **251/251**，本轮和累计文件清单见审计。 [单元测试](logs/unit_tests.txt) · [冻结校验](logs/frozen.txt) · [范围审计](AUDIT.md)
