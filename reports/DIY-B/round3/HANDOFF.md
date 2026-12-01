# DIY-P0-B-003 · 第一批采集交接

本轮真实 Isaac 录包待负责人提供。本页的本机步骤可由已有个人 Isaac 环境执行。离线检查在普通 CPU 上运行。

## 个人电脑最小采集步骤

1. 在个人 Isaac Sim 中打开已有授权场景和路线，启用 ROS 2 Bridge。用同一仿真钟发布 `/clock`、前向已校正 RGB-D、CameraInfo 与动态车体位姿。发布静态车体到相机变换，必要时明确配置 USD 相机局部轴。将相机发布设为名义 10 Hz、640×480，按设备的实际尺寸与速率记录。相机深度须来自该传感器的观测。仿真真值位姿如果用于定位，在来源中声明。
2. 复制下方 JSON 为个人运行配置。用 `ros2 topic list -t`、`ros2 topic info -v /tf_static` 和 `ros2 topic echo --once /clock` 核对实际话题、类型、静态 QoS 和时钟。修改相机 frame 名与外参来源。RGB 必须和深度注册到同一相机像素栅格。
3. 在已 source ROS 2 环境的个人终端启动录包，运行同一条路线约 30 个仿真秒。先记录整段，再从同一录包提取 5 秒前缀。仿真暂停可保留，仿真钟重置后另开一次录包。需要留出相机时设置 `usage: evaluation`，它的原片与标定只供评测。

| 默认 topic | 最小约定 |
|---|---|
| `/clock` | `rosgraph_msgs/msg/Clock`，与传感器 header 同属源仿真秒。 |
| `/front/rgb/image_rect`、`/front/rgb/camera_info` | `Image`、`CameraInfo`，无畸变的 RGB8/BGR8，K 或 P 在配置中声明。 |
| `/front/depth/image_rect` | 可选注册 `Image`。典型 32FC1 米或 16UC1 毫米，显式选择光轴 Z 或射线距离。 |
| `/tf`、`/tf_static` | `tf2_msgs/msg/TFMessage`。示例查 `odom → base_link → front_camera_optical_frame`。静态矩阵使用 transient-local QoS。也可明确配置 `pose_stamped` 与相机静态外参。 |

```bash
cp cfsd/sensors/isaac_example.json /path/to/my-capture.json
python -B -m cfsd.sensors.isaac_record --config /path/to/my-capture.json --plan
python -B -m cfsd.sensors.isaac_record --config /path/to/my-capture.json \
  --output /private/episode-01 --isaac-version YOUR_ISAAC_SIM_VERSION
ros2 bag info /private/episode-01/bag
```

按 Ctrl+C 结束，等待 recorder 写完 SQLite metadata。可选 `--wall-seconds 40` 仅限制本机墙钟，不保证仿真走过 30 秒。采集目录为 `config.json`、`recording.json`、`recorder.log`、`bag/metadata.yaml` 与 `bag/*.db3`。配置和采集来源、墙钟起止均随文件保留。大包交接私有只读目录并附 SHA-256，只交观测级 RGB/深度/标定/位姿。USD、网格、场景完整真值或评测答案不得放进建图输入。

## 现在可独立复跑的 CPU 检查

无需启动 Isaac 或 ROS。

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
work=$(mktemp -d)
unzip -q reports/DIY-B/round2/short-recording.zip -d "$work"
(cd "$work/short" && sha256sum -c SHA256SUMS --status)
python -m cfsd.sensors build-recording --manifest "$work/short/capture.json" \
  --calibration "$work/short/calibration.json" --output "$work/rig"
python -m cfsd.sensors validate-recording --data "$work/rig"
```

预期原版 loader 读出 53 张合成曝光、23 个组。短片内容 SHA-256（`SHA256SUMS` 文件）为 `f1296f5d5c302b0a68b8bc3d146de9f52828d12a476970de5a1ac919a3019da9`。D 可先消费 `$work/rig/observations.json`；第三轮转换器和单路批次补测继续追加。

## D 可直接消费的 5 秒首批

[下载 front-only Rig ZIP](first-5s-rig.zip)，包含 50 个单相机批次及两份可核对的启动入口。ZIP 的 SHA-256 是 `d55374b18bf87788ea693b5488361e3f1bbf2dcc57b002cd40503bbd30538d48`，Rig 目录的 `SHA256SUMS` 文件哈希是 `7fcdc6687f0609ef1e1f7b5625b18d289f52fcfc62dcf4306281c7caa835571b`。来源为第二轮程序合成整段，输入清单 SHA-256 为 `1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad`。同一配置的原始 left 原片及内外参由转换器另写评测目录，首批 ZIP 只封装前相机 Rig。

```bash
work=$(mktemp -d)
unzip -q reports/DIY-B/round3/first-5s-rig.zip -d "$work"
(cd "$work/rig" && sha256sum -c SHA256SUMS --status)
python -B -m cfsd.sensors validate-recording --data "$work/rig"
PYTHONPATH="$DIY_D_CHECKOUT:$PWD" python -B -m cfsd.geometry.stream \
  "$work/rig/observations.json" "$work/d" --first-only
```

本机已用 D 固定 SHA `ebb94d5e79329c910cc65648a30dcd8efd1c0d37` 复跑，首块 `front-0000` 含 1,690 个静态点，D 发出 `first_chunk_ready`。E 固定 SHA `c10743b4388245658ba8ce3064288d090a29bca8` 的离线入口读取同一 Rig 和该 D 缓存，首帧只有 front 原片。真实录包到位时使用 [第三轮转换说明](../../../cfsd/sensors/ROUND3.md)，格式同为 D 可读 Rig。
