# DIY-P0-C-006 · 首次交付

任务 60c7f2dcb16e75f31322649d4b6d62b406bca27e，基线 014d9a9b063cb2a74510349d4e2675f5ac27368c。私有 CPU 上独立复跑 B 组 38f209164a8915bd48eae9975c00770b5e985218 的两个片段。下游从 C 分支根目录运行，参数为新目录。

```bash
bash cfsd/enhance/round6_inputs.sh /tmp/c6-inputs
```

|独立采集|建图 / 留出|相机跨度|源就绪至目标最早测量的最小余量|传感器与位姿|
|---|---:|---:|---:|---|
|KITTI Raw 0009|41 / 10|5.171943424 s|82.201 ms|CAM02、稀疏 Velodyne、同索引 OXTS；传感器共有 5.155388179 s，无扫描去畸变。|
|IntRoLab stereo_outdoorA|96 / 24|14.873281956 s|124.983 ms|室外机器人左相机，深度由左右视差估计，位姿由双目 VO 估计。留出对不推进建图 VO 状态。无独立测距或相机轨迹真值。|

[kitti-split.json](kitti-split.json) 和 [outdoor-split.json](outdoor-split.json) 记录六个分区索引及 34 对曝光 ID。两组建图与留出 ID 交集均为空，rig 与 observed 曝光集合一致，分区文件校验通过。[B 原始来源与复跑条件](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/38f209164a8915bd48eae9975c00770b5e985218/reports/DIY-B/round6/RESULT.md)

KITTI 使用固定镜像 00bc059cab648642c9862d2070f3069460d6c45e，数据许可 CC BY-NC-SA 3.0。IntRoLab 使用官方 0.23.13 示例包，媒体无单列再分发许可。数据保留在私有目录。第二条独立道路记录、10–30 秒道路实测与真实侧向相机遮挡真值仍缺。
