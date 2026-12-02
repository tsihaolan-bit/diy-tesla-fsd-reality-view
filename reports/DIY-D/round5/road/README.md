# KITTI 04 连续道路实录

[纯 DIY 演示](preview.gif) · [首中末静帧](first-middle-last.png) · [原片与米制 SPZ 指纹](frames.json) · [105 个源文件指纹](raw-hashes.json) · [逐帧留出深度误差](evaluation.json)

KITTI Vision Benchmark Suite，Andreas Geiger、Philip Lenz、Christoph Stiller、Raquel Urtasun 等。德国 Karlsruhe 周边实车，道路彩色左相机与 Velodyne HDL-64 同步采样，使用序列 04 的 rectified P2、Tr、相对时间和官方 odometry 参考位姿文件 04.txt。上游提供每帧激光扫描和帧时刻，无逐点曝光时间。本演示把同步扫描按该帧位姿投影，同一像素取最近轴向深度。独立道路补测的输入由 D 从公开小切片读取，B 的正式输入是室内机器人实录。[KITTI](https://www.cvlibs.net/datasets/kitti/eval_odometry.php) · [固定镜像](https://github.com/aziz-hamadi/3D-scene-reconstruction-using-camera-Lidar-with-KITTI-dataset/tree/00bc059cab648642c9862d2070f3069460d6c45e/KITTI_SAMPLE/ODOMETRY)

连续 51 个曝光，首尾 5.207869 秒。每第 5 次曝光整帧留出，41 帧融合后产生 9 个历史快照。左图为建图曝光，右图按同一相机位姿投影静态地图。黑暗空区缺乏观测，前方行驶车辆可能留下静态融合重影。GIF 慢放，图下标注传感器时间。改动包括选帧、投影、点云体素融合、缩放、拼接与文字标注。此目录派生媒体沿用 KITTI 的 CC BY-NC-SA 3.0，代码许可独立。[数据登记与许可](https://registry.opendata.aws/kitti/) · [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/)

在 D 检出根目录运行，需 Python、NumPy、Pillow。命令只取这 105 个固定源文件，可以复用已缓存原始数据。用新目录保存结果。

```bash
w=$(mktemp -d)
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -B -m cfsd.geometry.road_clip "$w/raw" "$w/out"
cmp "$w/out/raw-hashes.json" reports/DIY-D/round5/road/raw-hashes.json
cmp "$w/out/demo/frames.json" reports/DIY-D/round5/road/frames.json
cmp "$w/out/evaluation.json" reports/DIY-D/round5/road/evaluation.json
```

[直接下载首中末几何交换包](checkpoints.zip)。每个目录给出相机原片、彩色米制 PLY、SPZ、输入包标定、位姿及截止、该曝光 LiDAR 的米制轴向深度和布尔支持图。测量目录仅对应当前曝光；融合地图累积到该目录标明的历史截止。完整九快照 E 场景仍由上面的命令生成。可直接用 `cmp "$w/out/checkpoints.zip" reports/DIY-D/round5/road/checkpoints.zip` 检查发布包。
