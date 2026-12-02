# DIY-P0-A-007 · 首份同源基线

固定任务 `1ba35962d3c35b74d0aa63cb615a79eecab79370`，开发基线 `676a9931a360d4a5451c441d6aac95606b6ccfe6`。B KITTI 观测 `38f209164a8915bd48eae9975c00770b5e985218`，D `97ef3c48cb1cc4dd1a5719993f14bba46d936777`，E `77ef8577551aafff98ece7505a8d54e1e36a2731`。公开道路实拍共有传感器窗口 5.155 秒，共 51 个 CAM02 曝光。映射只读 41 个 B 建图曝光，10 个隔离曝光可作为 A 的展示目标。

原片与 R6 纯几何的 CPU 点投影已按每个曝光的 CAM02 内参、米制位姿和原生 1242×375 画布配对。使用 A 第六轮在同一 B 输入上生成的实际 D 会话，保留两个历史发布点。按源时间排序选择已就绪的快照。首末快照点数和 SPZ 都锁定，无学习步骤。黑色表示本参考投影未得到近邻深度像素。该参考录像的 24 fps 是编码帧率。真实 Spark 渲染和换图性能另测。 [逐帧相机、源和地图哈希](evidence/kitti-point-baseline.json) · [视频规格](evidence/kitti-point-video.json)

运行时设置以下路径。第一条调用仅生成比较图像、编码 MP4 和三处原生像素无损裁切，输入目录只读。

```bash
R7_PY=/path/to/private/python
R6_KITTI=/private/r6/kitti
R6_D_SESSION=/private/r6/kitti-e2e/capture-01/d
R7_OUT=$(mktemp -d)
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES= \
  "$R7_PY" -B -m cfsd.repro.road_compare \
  --capture "$R6_KITTI" --geometry "$R6_D_SESSION" --out "$R7_OUT/kitti-reference"
```

生成 `same-view-baseline.mp4`、`baseline.json` 和 `crops/`。A 的实际私有产物目录为 `/workspace/scratch/diy-a-round7/kitti-point-baseline`。从无缓存状态按第六轮命令生成 `kitti` 与 D 会话。源数据和衍生媒体遵守 KITTI CC BY-NC-SA 3.0，引用 Andreas Geiger、Philip Lenz、Christoph Stiller、Raquel Urtasun 等。 [R6 复跑](../round6/RUN.md#公共来源短窗与合成回归) · [资料许可](https://registry.opendata.aws/kitti/)
