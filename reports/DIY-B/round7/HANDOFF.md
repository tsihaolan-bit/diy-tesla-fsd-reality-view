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

- 训练 Rig 索引 SHA-256 `1271eccfdeffd3af9a353c37389162560dd0525d00c79cfcde62b4c008200bd1`。原版 `rv.sources.load_rig` 在基线 `38f209164a8915bd48eae9975c00770b5e985218` 的实现上实际读取了 41 张 1242×375 PNG。路径、时间、K 全部一致，重建的 CAM02 相机矩阵与 R6 逐元素最大差为 0。训练 Rig 含单路 `front` 和建图曝光。
- R6 建图索引 SHA-256 `d6c0684354e2ee4b7bb3bb1a64e1a870dec5383997e394a2f90d52758d49cfba`，D Rig 索引 `e6dab7161a9dd2e5c09cecaa49f773c39eacfd20a7c0f397fec2e2002c7a0fa0`。
- `kitti_clip` 同时在本机生成 `kitti/evaluation`，只向 C/A 提供。训练只用 `training`，几何只用 `kitti/rig` 或 `kitti/observed`；组间交接不包含整棵 `kitti`。
- 云端 B 的产物放在 `/workspace/scratch/diy-b-round7/training` 和 `/workspace/scratch/diy-b-round5-road/kitti/rig`。其他私有环境按上述命令重建。Git 发布代码和索引哈希，媒体遵循 KITTI CC BY-NC-SA 3.0。 [KITTI 数据与条款](https://www.cvlibs.net/datasets/kitti/) · [固定源数据](https://github.com/aziz-hamadi/3D-scene-reconstruction-using-camera-Lidar-with-KITTI-dataset/tree/00bc059cab648642c9862d2070f3069460d6c45e/KITTI_SAMPLE/RAW/2011_09_26)
