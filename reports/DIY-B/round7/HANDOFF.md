# DIY-P0-B-007 · KITTI 0009 首次交接

训练源沿用 R6 固定 CAM02 的 41 帧，原始 RGB、相机标定和米制 OXTS 位姿。D 的米制几何读取 `kitti/rig/observations.json`，原版训练入口 `tools/train_gs.py --kind rig --src "$w/training"` 读取 `training/rig.json`。先分别将两个目录交给用到它们的消费者。

```bash
export OPENBLAS_NUM_THREADS=1
w=$(mktemp -d)
python -B -m cfsd.sensors.kitti_clip --output "$w/kitti"
python -B -m cfsd.sensors.kitti_training --observed "$w/kitti/observed" --output "$w/training"
python -B -m cfsd.sensors validate-recording --data "$w/kitti/rig"
(cd "$w/training" && sha256sum -c SHA256SUMS)
```

- 训练 Rig 索引 SHA-256 `23ce5b5a80ebb178a5078c5ac376001a4e35e104bfcde7d026b6d6a5eb1a42a3`。原版 `rv.sources.load_rig` 在基线 `38f209164a8915bd48eae9975c00770b5e985218` 的实现上实际读取了 41 张 1242×375 PNG。路径和时间与 R6 一致，位姿矩阵最大元素差为 0。训练 K 的主点加 0.5 像素，匹配 gsplat 的半整数像素中心。原生评测保持 KITTI 整数像素中心。训练 Rig 含单路 `front` 和建图曝光。
- R6 建图索引 SHA-256 `d6c0684354e2ee4b7bb3bb1a64e1a870dec5383997e394a2f90d52758d49cfba`，D Rig 索引 `e6dab7161a9dd2e5c09cecaa49f773c39eacfd20a7c0f397fec2e2002c7a0fa0`。
- `kitti_clip` 同时在本机生成 `kitti/evaluation`，只向 C/A 提供。训练只用 `training`，几何只用 `kitti/rig` 或 `kitti/observed`。组间交接不包含整棵 `kitti`。
- 云端 B 的产物放在 `/workspace/scratch/diy-b-round7/training-raster` 和 `/workspace/scratch/diy-b-round5-road/kitti/rig`。其他私有环境按上述命令重建。Git 发布代码和索引哈希，媒体遵循 KITTI CC BY-NC-SA 3.0。 [KITTI 数据与条款](https://www.cvlibs.net/datasets/kitti/) · [固定源数据](https://github.com/aziz-hamadi/3D-scene-reconstruction-using-camera-Lidar-with-KITTI-dataset/tree/00bc059cab648642c9862d2070f3069460d6c45e/KITTI_SAMPLE/RAW/2011_09_26)

## CAM03 同期评测

```bash
python -B -m cfsd.sensors.kitti_stereo --observed "$w/kitti/observed" --output "$w/targets"
python -B -m cfsd.sensors.kitti_stereo --observed "$w/kitti/observed" \
  --temporal "$w/kitti/evaluation" --output "$w/evaluation"
(cd "$w/targets" && sha256sum -c SHA256SUMS)
(cd "$w/evaluation" && sha256sum -c SHA256SUMS)
```

- `targets/targets.json` 是分离的姿态清单，只含 41 个建图时间编号对应的 CAM03 标定和查询姿态，严格共有窗内有 39 个。目录只有清单与 SHA256SUMS，不读取右相机像素或 R6 时间留出。本地路径 `/workspace/scratch/diy-b-round7/targets`，索引 SHA-256 `6ae0860530f92bd9ed9688ae8159c70de25e90cd256b9a91361c55d27e57c8c8`。
- `evaluation/reference.json` 和随附媒体仅供 C/A。51 张 CAM03 原始 PNG 中，索引 1–49 位于 5.155388179 s 严格共有窗。索引 0 和 50 保留作边界诊断。10 张 CAM02 时间留出维持原 R6 清单和哈希，位于 `evaluation/left_temporal`。本地路径 `/workspace/scratch/diy-b-round7/evaluation`，索引 SHA-256 `985a6ec3428ff6b6fbda8458833e895a2de43000f940df14b13e7b1f9379211d`。
- `left_observed` 是原分辨率左相机 LiDAR 支持，`right_new` 是右相机有 LiDAR 支持的候选新显露区。`right_visibility` 用 0 表示无已确认支持，1 表示共同可见回波，2 表示右相机前层回波超出左成像范围，3 表示右相机前层回波在同一左像素落在较近回波后方。原生三处 ROI 的时间、像素边界、RGB 哈希及各类覆盖读 `reference.json.crops`。
- C 使用 `source_index` 对齐现有短片清单的 `cam03-NNNN`。像素坐标为原生 1242×375 整数中心，裁切框为左上含、右下不含。位姿采用相同编号的 OXTS 公共刚体，曝光时刻逐路记录。本地评测与传给 G 的模型输入分开保存。

## 独立公路片段

```bash
python -B -m cfsd.sensors.comma_clip --output "$w/comma-highway"
(cd "$w/comma-highway" && sha256sum -c SHA256SUMS)
```

在 comma.ai 固定官方样例上跑通 200 张 1164×874 的 I-280 公路原始曝光，跨度 19.899721 秒。相机为前向 EON，标定用公开的标称针孔参数，位姿用发布方融合 INS/GNSS/视觉的米制轨迹。产物 `comma-highway/clip.json` 与 `rgb/`，索引 SHA-256 `0dbe0c7286cc96fc79a750dc20cdb2322437ae28d7ed142194f03269bd88b02b`。只取 37,597,866 字节的单个分段与四个位姿数组。此路段适用于原片/轨迹对照，源数据没有双目或实测深度。云端路径为 `/workspace/scratch/diy-b-round7/comma-highway`。 [官方固定样例](https://github.com/commaai/comma2k19/tree/4c7f1a6e1957745beadc1def0e7225f559b09a2a/Example_1) · [发布方数据许可](https://huggingface.co/datasets/commaai/comma2k19)
