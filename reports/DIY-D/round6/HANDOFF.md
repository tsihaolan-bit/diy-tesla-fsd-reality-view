# D 第六轮首批 KITTI Raw 0009

[纯 DIY 同机位演示](kitti.gif) · [首中末输入与 SPZ 指纹](kitti-frames.json)

输入为 B 固定提交 38f209164a8915bd48eae9975c00770b5e985218，建图目录索引 d6c0684354e2ee4b7bb3bb1a64e1a870dec5383997e394a2f90d52758d49cfba。41 次建图曝光、10 次时间留出，CAM02 原始跨度 5.171943424 秒。截止取 B 已验证包的 RGB、激光、OXTS 全部可用时刻。E 可直接指向 run/live，C 使用单独的 kitti/evaluation。快照序号为 0、20、40。

在 D 检出根目录运行，需 Python、NumPy、Pillow。

```bash
w=$(mktemp -d)
b=38f209164a8915bd48eae9975c00770b5e985218
git fetch --no-tags origin "$b"
git archive "$b" cfsd/sensors | tar -xC "$w"
PYTHONPATH="$w:$PWD" OPENBLAS_NUM_THREADS=1 python -B -m cfsd.sensors.kitti_clip --output "$w/kitti"
bash cfsd/geometry/round6_replay.sh "$w/kitti/observed" "$w/run" 0 warm 20
python -B -m cfsd.geometry.session_export "$w/run/live" "$w/scene"
```

左图为 KITTI CAM02 原片，右图按相同位姿投影 D 的米制融合点云。KITTI Vision Benchmark Suite，Andreas Geiger、Philip Lenz、Christoph Stiller、Raquel Urtasun 等。GIF 经缩放、彩色点投影和标注，按 CC BY-NC-SA 3.0 提供。镜像固定至 00bc059cab648642c9862d2070f3069460d6c45e。[数据与许可](https://registry.opendata.aws/kitti/) · [B 的来源、标定与姿态](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/38f209164a8915bd48eae9975c00770b5e985218/reports/DIY-B/round6/HANDOFF.md)
