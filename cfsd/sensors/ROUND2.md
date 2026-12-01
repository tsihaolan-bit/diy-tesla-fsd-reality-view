# 第二轮录制入口

录制器生成双相机目录序列，准入器输出原版 Rig 及其旁路。依赖为 Python 3.11+、NumPy、Pillow。使用原版 `rv.sources.load_rig` 验证每个摄像头的实际姿态、时间和匹配结果。第一轮的 `build` 和 `validate-capture` 入口继续可用。 [共用记录、固定种子与哈希](../../reports/DIY-B/round2/HANDOFF.md)

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=
work=$(mktemp -d)
python -m cfsd.sensors.capture_sequence --variant short --output "$work/short"
(cd "$work/short" && sha256sum -c SHA256SUMS --status && sha256sum SHA256SUMS)
python -m cfsd.sensors build-recording --manifest "$work/short/capture.json" \
  --calibration "$work/short/calibration.json" --output "$work/short-rig"
python -m cfsd.sensors validate-recording --data "$work/short-rig"
```

默认 `--mode multi-required` 要求至少两台已登记相机且至少一个完整组。零组或缺相机会打印诊断 JSON、返回 2、保留输出目录为空缺状态。使用 `--mode diagnostic` 可发布仍可读的单路或未同步数据，`multi_camera_synchronized` 标明其准入状态。无可读曝光或记录非法时返回 1。同步与几何可用性独立判断。

`--tolerance-ns` 默认 20,000,000，接受条件为绝对纳秒差严格小于容差。精确纳秒相等距离取较早曝光。原版 loader 使用浮点秒，旁路分别记录精确组数及原版组数和两者差异。清单可乱序，导出按时间整理，每路重复时间或重复帧 ID 拒收。`--max-skew-ns` 控制几何采样相对其 RGB 的独立窗口，默认 50,000,000。未来 RGB 与超窗几何在访问对应文件前过滤。有效深度和点云分别计数。

| 文件 | 用法 |
|---|---|
| `rig.json` | 原版时间轴和相机标定。所有曝光的浮点秒相对最早保留的 RGB。 |
| `snapshot.json` | 源帧 ID、相机 ID、`rig_index`、精确采样时间、主相机与方向、原世界和本地变换。 |
| `sync_groups.json` | 原版 loader 对照、精确同步组、带符号时差分布、未匹配曝光原因。组的 `available_at_ns` 取成员实际采纳的最新传感器时间，到这个截止点才可同时使用这个组。 |
| `sensor_diagnostics.json` | 分相机和传感器的保留/缺失/超窗/截止统计，另有逐帧状态、偏差分布和非空几何计数。 |
| `admission.json` | 单路读取、多路同步、几何可用三项状态与本次发布决策。 |
| `coordinate_mapping.json` | 行主序 `T_local_source_world`、`T_source_world_local`、归零平移、相机方向和实际源像素往返证据。 |
| `observations.json` | D 的 `diy-d-rig/1`，原有字段保持兼容，同时带输入哈希和来源/坐标信息。 |
| `scene_manifest.json` | 第一轮 Python 兼容桥，其中纳秒是 Python JSON 整数。JS 客户端使用其余旁路中的十进制字符串。 |

`capture_provenance` 独立记录 `acquisition`、`container`、`nature`。本批目录序列是 `procedural / directory_sequence / synthetic`，同一录制的 ROS 2 回环是 `procedural / rosbag2_sqlite3 / synthetic`。旧标签无法恢复字段时保留 `unknown`，并标 `basis: legacy_mapping`。D 保留实际传感器 ID、同一曝光坐标及其输入哈希。E 读取 `source_descriptor` 和 `camera_metadata` 的兼容别名，以实际曝光选择 front/left。 [E 实测切换用例](../../reports/DIY-B/round2/cross_check.json)

## 离线 ROS 2 bag

仅在自己的环境安装可选依赖。该入口读取带 `metadata.yaml` 的 ROS 2 SQLite3 目录，通过显式 topic 映射与外参标定产生目录序列。回环使用同一短片每机位前四帧，写入标准 ROS 2 CDR 消息再读回。Bag receipt 时间和实际 header 采样时间都保留用于诊断，建立采集时间轴时使用 header。

```bash
python -m venv "$work/bag-venv"
"$work/bag-venv/bin/python" -m pip install -r cfsd/sensors/requirements-bag.txt
cpu="$work/bag-venv/bin/python"
"$cpu" -m cfsd.sensors.bag write-fixture --manifest "$work/short/capture.json" \
  --calibration "$work/short/calibration.json" --output "$work/bag"
"$cpu" -m cfsd.sensors.bag read --bag "$work/bag/recording" --topics "$work/bag/topics.json" \
  --calibration "$work/bag/calibration.json" --output "$work/bag-read"
"$cpu" -m cfsd.sensors build-recording --manifest "$work/bag-read/capture.json" \
  --calibration "$work/bag-read/calibration.json" --output "$work/bag-rig"
"$cpu" -m cfsd.sensors validate-recording --data "$work/bag-rig"
```

| 默认 topic | ROS 消息与含义 |
|---|---|
| `/diy_capture/{front,left}/image_rect` | `sensor_msgs/msg/Image`，校准后的 RGB8/BGR8。 |
| `/diy_capture/{front,left}/camera_info` | `sensor_msgs/msg/CameraInfo`，已经校正、未裁剪，K 与 P 的相机部分一致。 |
| `/diy_capture/ego/pose` | `geometry_msgs/msg/PoseStamped`，原世界下的车体姿态。 |
| `/diy_capture/{front,left}/depth_registered` | 可选 `sensor_msgs/msg/Image`，注册光轴 Z，16UC1/mm 或 32FC1/m。 |
| `/diy_capture/front/points` | 可选 `sensor_msgs/msg/PointCloud2`，无组织 float32 XYZ 局部坐标。 |

这个小型入口按相同 header 时刻匹配 RGB、内参、位姿及可选几何；实车不同步的 TF、时间插值、ROS 1 与 MCAP 格式需另做适配。读取结果中的 `bag_diagnostics.json` 记录 topic 缺失、乱序、重复和每帧失败原因。重复时刻的消息会标为歧义，缺 RGB 内参或位姿则跳过该曝光，单路结果仍可诊断。真实采集需提供实测外参和核验后的时钟域。
