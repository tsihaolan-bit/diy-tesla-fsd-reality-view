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
