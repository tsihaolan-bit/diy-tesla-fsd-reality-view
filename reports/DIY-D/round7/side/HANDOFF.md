# v7.1 KITTI 04 · D 的侧视车辆分层交接

[修复后首中末三份 Web 地图](kitti04-web.zip) · [原版固定 SPZ 与源片](../../round5/road/checkpoints.zip) · [同姿态独立投影，上原版、下分层](kitti04-side.png)

从 D 检出根目录运行，Python 需 NumPy、Pillow。可将 raw 指到已有 KITTI 04 的 105 个固定小样文件；否则命令会获取同一片段。每次用新输出目录。

```bash
w=$(mktemp -d)
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
python -m cfsd.geometry.road_clip "$w/raw" "$w/before"
python -m cfsd.geometry.road_clip "$w/raw" "$w/after" --split-lead-vehicle
```

E、G 取同一个目录中的 static.spz、timeline.json 与 objects/f00000.spz。每一时刻只画该目录的一份静态图和一份当前物体。原生道路源曝光依次为 kitti04-000000、000025、000050。末帧为 5207869000 ns，原版静态 SHA-256 为 `578b2ad001316aee04e72b3a7c48a673b44348cfc285da2924c6cf3c18e36a60`，修复后为 `5a8d091f4f8bfe91e74246a211d6b555d72a7bcb00867cc60e6a0194861a4844`。原始地图与回滚路径可直接复用 before。数据及派生图像按 KITTI CC BY-NC-SA 3.0 使用。
