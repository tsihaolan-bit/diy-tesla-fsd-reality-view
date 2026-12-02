# DIY-P0-B-005 首个连续实录

使用 IntRoLab 官方 RTAB-Map ROS 示例包的 **AZIMUT-3 室内移动机器人** 实录。默认从录包开头约 60 秒处选 30 秒窗口。实测 247 对 640×480 RGB-D，实际首尾跨度 29.986566607 秒，最大 RGB 间隔 168.010037 ms。RGB 和配准深度的最大时间差为 18.670649 ms，轮式里程计的最大取样年龄为 20.689087 ms。位姿由原始轮式里程计与每帧头部 TF 相乘，深度是 OpenNI 实测配准光轴 Z。本片有单独的 2D 激光话题，导入使用 RGB-D。

在 B 仓库根目录运行。目标目录须为新目录。命令下载 229,880,373 字节的官方单一 SDK 示例，也可传 `--archive /private/demo_mapping_bag.zip` 复用本地副本。

```bash
w=$(mktemp -d)
python -m venv "$w/venv"
py="$w/venv/bin/python"
"$py" -m pip install -r cfsd/sensors/requirements-bag.txt
OPENBLAS_NUM_THREADS=1 "$py" -B -m cfsd.sensors.robot_capture --output "$w/robot"
"$py" -B -m cfsd.sensors validate-recording --data "$w/robot/rig"
"$py" -B -m cfsd.sensors.timed_replay --input "$w/robot/observed" --output "$w/feed"
```

- **A/D/E** 接收 `rig/observations.json` 的归档 Rig，或实时使用 `feed/receipts.jsonl` 指向的自足 chunk 与 `packet.json`。实时消费者只接收 `feed/`，映射源按原始不规则曝光时刻投递。
- **C** 单独获得 `evaluation/reference.json` 和同目录中每第五次曝光的 49 个 RGB、配准深度、位姿、标定和支持掩码。映射目录及 Rig 仅含其他 198 帧，原时间戳保留。对单相机采用时间留出。
- 官方 ZIP SHA-256 `efed08b29c3196e095f5e54d1bb0020c25b7126b2cf5b6c52f4db79d9ac53b8b`，映射索引 `5367977d486ac351f7e0aa64d6baf882482dd498ec98e7114735fb98ba3bee58`，Rig 索引 `69663f10f54290572afb89c63e57fc9301c13b4181bffc1b416bc9d798ba86ab`，留出索引 `9286a5952c0567ac386935cb24ef2af4909ea97d6b0c1501361230624f0c11b0`。
- RTAB-Map ROS 代码为 BSD-3-Clause。官方发布提供本地示例复跑，压缩包没有单独的媒体再分发许可。本分支提供命令与清单哈希。 [官方样例](https://github.com/introlab/rtabmap_ros/releases/tag/0.23.13) · [传感器话题](https://github.com/introlab/rtabmap_ros/blob/ros2/rtabmap_demos/launch/robot_mapping_demo.launch.py) · [代码许可](https://github.com/introlab/rtabmap_ros/blob/0.23.13/LICENSE)
