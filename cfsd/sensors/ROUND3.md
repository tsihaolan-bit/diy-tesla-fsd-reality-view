# Isaac 个人录制与 CPU 离线转换

第三轮新增 Isaac ROS 2 SQLite bag、目录序列转换、映射/评测分区和单相机批次索引。第一、二轮入口和格式仍可复验。 [本机采集指令、最小话题和首批 ZIP](../../reports/DIY-B/round3/HANDOFF.md)

## 用一个 episode 生成整段与前缀

从一个 30 秒录包转换两次，5 秒和 30 秒使用同一个主相机首个有效曝光作起点。窗口左闭右开，上界还受观测截止和源时钟边界限制。短录包保留实际跨度，`episode.json` 分别给出请求段长和末个主相机曝光。默认目标 10 Hz、640×480。输出中的端点尺寸、话题计数和间隔来自输入，首批合成回归为 64×40。

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=
work=$(mktemp -d)
python -m venv "$work/venv"
cpu="$work/venv/bin/python"
"$cpu" -m pip install -r cfsd/sensors/requirements-bag.txt
"$cpu" -m cfsd.sensors.isaac_convert --format bag --input /private/episode-01 \
  --seconds 5 --output "$work/prefix"
"$cpu" -m cfsd.sensors.isaac_convert --format bag --input /private/episode-01 \
  --seconds 30 --output "$work/segment"
"$cpu" -m cfsd.sensors.isaac_convert --verify "$work/prefix"
"$cpu" -m cfsd.sensors.isaac_convert --verify "$work/segment"
```

目录入口读取包含 `capture.json`、`calibration.json` 和相对资源的受控目录。录包或目录里的真实外参矩阵必须来自明确标定。目录中的相机外参使用原有 OpenCV RDF 约定。Isaac 目录须有 `recording.json`，给出版本、源类 `isaac`、位姿来源 `simulator_ground_truth|simulated_odometry` 和 Unix 墙钟起止。可选 `clock_trace.json` 是按 receipt 排序、包含 `receipt_ns` 和 `simulation_ns` 的数组。没有这条证据时无法检查源钟重置，报告会标明。其他采集目录没有已知墙钟时保留 null。

```bash
python -m cfsd.sensors.capture_sequence --variant full --seed 42002 --output "$work/r2"
python -m cfsd.sensors.isaac_convert --format directory --input "$work/r2" \
  --seconds 5 --holdout-camera left --output "$work/r2-prefix"
python -m cfsd.sensors.isaac_convert --verify "$work/r2-prefix"
```

## 坐标、时钟与深度边界

- 原世界须声明右手 FLU 或 RDF。矩阵使用 `T_parent_child`，按列向量作用。相机校准统一为 OpenCV RDF。若 TF 子坐标采用 USD 右/上/后（RUB），用明确的 `tf_camera_axes: rub` 将静态变换换基。恢复原世界用 `rig/coordinate_mapping.json` 的双向矩阵。
- `pose.mode: tf` 使用配置的静态和动态 topic 查 `world_frame → ego_frame` 与静态相机链。动态 TF 取曝光时刻及之前最近值，默认示例上限 50 ms，不用未来样本。重复相同静态外参允许，冲突、换父节点和循环报错。也可用 `pose_stamped`，topic 指向车体在配置世界中的 PoseStamped。静态外参可用 TF，也可在相机下显式填写 `T_ego_sensor`。
- RGB 使用 header 的源仿真时间。CameraInfo 使用相同或不晚于 RGB 且在允许年龄内的有效标定。K 要求零畸变。选矩阵 P 时须已校正、无非零双目平移。记录相机 frame ID 及采用的 TF、CameraInfo 时间。
- 注册深度须在同一 RGB 光学系，依已声明容差做最近一对一匹配，等距选较早者，超过段截止或容差的深度剔除。32FC1 对应米，16UC1 对应毫米。声明 `optical_z` 或 `ray_range`，后者用像素和 K 算出单位射线，将距离转换为光轴 Z。规范输出为米制 NPY，非正值、非有限值和声明无效值为零。未注册、未知意义或单位冲突报错。bag 入口覆盖相机与位姿话题，目录可继续使用已有 LiDAR 旁路。
- `/clock` 用独立 recorder receipt 排序，仿真钟重复和大的 receipt 间隔单独记录。大的间隔是暂停候选证据。发现时钟倒退会拒绝整个 episode，重置后另录。采集墙钟只取录包 sidecar，仿真时间不伪装成墙钟；合成协议包的墙钟是明示的注入值。

## 交接输出

| 路径 | 用途 |
|---|---|
| `rig/observations.json` | D 的既有摄像头 Rig 接口。只有建图相机。 |
| `mapping_batches.json` | 记录精确可用时间和各批曝光。单相机每个已保留曝光形成一个批次；多相机继续要求完整同步组。 |
| `rig/rig.json`、`rig/snapshot.json` | 原版 loader、精确时钟、来源和相机标定。 |
| `observed/` | 所选映射观测。其 `SHA256SUMS` 可独立校验。 |
| `evaluation/` | 可选留出相机原片、曝光、内外参与单独校验清单。D 只获得 Rig/checksum 包，严禁提供此路径给建图。 |
| `evidence/first.png`、`evidence/last.png` | 主相机首末 RGB 和可定位的曝光 ID。 |
| `episode.json`、`PACKAGE-SHA256.json` | 可复现输入身份、根与各树输出哈希、真实消息数或目录帧数、丢帧/错时、姿态和深度来源。 |

离线包仅读取受控观测话题。USD、场景网格、留出原片和评估参考不纳入重建。实际带宽、ROS 2 Bridge 环境和个人 Isaac 场景仍需用实际录包验证。

```bash
"$cpu" -m cfsd.sensors.isaac_protocol --input "$work/r2" --output "$work/ros-protocol"
"$cpu" -m cfsd.sensors.isaac_convert --format bag --input "$work/ros-protocol" \
  --seconds 5 --output "$work/protocol-rig"
"$cpu" -m cfsd.sensors.isaac_convert --verify "$work/protocol-rig"
"$cpu" -m unittest discover -s cfsd/sensors/tests -v
```
