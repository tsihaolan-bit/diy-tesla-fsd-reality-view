# DIY-P0-B-006 · 首个道路短窗

KITTI Raw `2011_09_26_drive_0009_sync` 镜像钉在 `00bc059cab648642c9862d2070f3069460d6c45e`。四路相机和 Velodyne 均有 0–50 号文件，OXTS 有 447 条记录。镜像保留了当天标定和 447 行原始时间索引，共有载荷覆盖 **5.155388179 秒**，CAM02 曝光首尾 **5.171943424 秒**，同号各传感器与 CAM02 最大相差 **11.274562 ms**。从固定镜像实际下载了 CAM02 RGB、Velodyne XYZI 和同号 OXTS 三类载荷，共 **138,810,113 字节**。

```bash
w=$(mktemp -d)
OPENBLAS_NUM_THREADS=1 python -B -m cfsd.sensors.kitti_clip --output "$w/kitti"
python -B -m cfsd.sensors validate-recording --data "$w/kitti/rig"
python -B -m cfsd.sensors.timed_replay --input "$w/kitti/observed" --output "$w/feed" --rate 1
```

- A/D/E 使用 `rig/observations.json` 或到期才写入的 `feed/receipts.jsonl` 与其 D packet。共有 **41** 个建图曝光，同号 OXTS 时刻参与可读时间。
- C 单独用 `evaluation/reference.json` 的 **10** 个时间留出。每帧含原色图、稀疏光轴 Z、支持掩码、原 XYZI 数组、标定、曝光及以米为单位的实际 OXTS 位姿。最近 Z 逐像素保留，未观测像素为零，每 frame 有 16,529–19,555 个支持像素。
- 建图索引 SHA-256 `d6c0684354e2ee4b7bb3bb1a64e1a870dec5383997e394a2f90d52758d49cfba`，Rig 索引 `e6dab7161a9dd2e5c09cecaa49f773c39eacfd20a7c0f397fec2e2002c7a0fa0`，留出索引 `f5bae12c617ef7e9d64142a470ebad7d54cfba3fc9a8998f60bd7d78dd5cbdea`。
- 场景为真实道路，时间按实际索引。KITTI 采集资料按 CC BY-NC-SA 3.0 登记，镜像的代码许可单独记录为 GPL-3.0。本交接发布导入代码、命令和哈希，原图及派生媒体在本地生成。 [固定镜像](https://github.com/aziz-hamadi/3D-scene-reconstruction-using-camera-Lidar-with-KITTI-dataset/tree/00bc059cab648642c9862d2070f3069460d6c45e/KITTI_SAMPLE/RAW/2011_09_26) · [KITTI 官方条款](https://www.cvlibs.net/datasets/kitti/) · [采集与同步](https://www.cvlibs.net/datasets/kitti/raw_data.php)

## 独立室外双目实录

IntRoLab 官方 `stereo_outdoorA_bag.zip` 的第 172–187 秒为室外移动机器人。精确结对 240 次原始曝光，每两次取一次后保留 120 对，实际跨度 **14.873282 秒**。B 解析了双侧 Bayer RGB、两组 CameraInfo 和 TF。配准深度由 0.119691661 m 的标定基线和左右一致的双目视差计算。位姿使用米制双目视觉里程计，映射位姿求解不从留出更新。分离车轮 TF 的路程与视觉路程分别为 7.485 m 和 7.319 m。

```bash
# 私有环境同时具备 rosbags 与 opencv-python-headless。
python -B -m cfsd.sensors.outdoor_stereo --output "$w/outdoorA"
python -B -m cfsd.sensors.timed_replay --input "$w/outdoorA/observed" --output "$w/outdoor-feed" --rate 1
```

单一 SDK 样例 ZIP 为 663,758,550 字节。可用 `--archive /private/stereo_outdoorA_bag.zip` 复用其 SHA-256 为 `051a368f897b3c539f44c7110e1f4856bec9ccbe2fe7b44ec8dafd7f6f8805a5` 的本地副本。建图 96 帧索引 `178a03761b469d8525e24354d0ddbb03af8b08c9e339271830ad75b5dd50c840`，独立留出 24 帧索引 `6beed7003fa244d51f84ac89c6ea168407e7f0c55f05f43c60da94b72cc61467`，Rig 清单索引 `30de46d1ee8f356ee8a0db7aeb9a90b300a8ec70f3b15c7bf75a3ee79d99e6ab`。官方 SDK 提供本地复跑；样例 ZIP 无独立再分发许可。 [官方样例](https://github.com/introlab/rtabmap_ros/releases/tag/0.23.13) · [官方双目示例入口](https://github.com/introlab/rtabmap_ros/blob/ros2/rtabmap_demos/launch/stereo_outdoor_demo.launch.py)

## 主线五秒输入

原 AZIMUT-3 的 198 / 49 帧与上一轮一致。下面从原包中按源时钟截取 5 秒，映射端只取前缀中到时的文件，C 独立用对应留出。

```bash
python -B -m cfsd.sensors.robot_capture --output "$w/az3"
python -B -m cfsd.sensors.capture_prefix --observed "$w/az3/observed" \
  --evaluation "$w/az3/evaluation" --output "$w/az3-prefix"
```

KITTI 的首个 Velodyne 时刻比 CAM02 早 10.615950 ms。实时 D 会话以首批最早测量为原点，B 仍按首个 RGB 的原始时序播放，并等每批 OXTS 和深度齐备。可复用修正后的批次包作为 D 输入，源清单和媒体哈希与首发一致。
