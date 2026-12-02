# Windows RTX 5070 Ti Laptop · KITTI 0009 同机对比

| 原速 MP4 | 首个可用场景画面 | 第 51 组纳入地图 | 最终视频写完 |
|---|---:|---:|---:|
| [Open Reality View Light](Light.mp4) | 11.57 s | 25.36 s | 25.93 s |
| [天空修复 DIY + DLSS Quality](DIY.mp4) | 95.29 s | 42.16 s | 102.13 s |

Light 在建图过程中同步出图，首帧可见自车和背景，街景随观测增加才逐渐出现。11.57 秒是首张显示画面的时间，首次能辨认完整路面的时刻未单独计量。DIY 先建完整地图，再加载查看器和动态车辆层，所以首图晚于建图完成。

三列为从启动计起的累计净耗时。Light 通过单调时钟记录上游温控函数的进入和返回，以及显式散热休眠，扣除这些时间区间的并集；只去掉温控，不去掉模型加载、CPU/GPU 同步或编码。Light 写完时墙钟 1752.87 s，扣除 1726.94 s。DIY 的原生流程没有显式散热等待。[逐事件墙钟、净耗时及输入输出 SHA256](timing.json)

输入是 KITTI Raw 2011_09_26_drive_0009_sync 的同一批 51 组实测数据。两路只读使用 B 的既有四目相机、Velodyne、标定与 OXTS 位姿包，以及灰度双目与激光配准深度。按组内所有传感器实际到达的最晚时刻播放，从首帧至末帧共 5.175706 秒。视频均逐帧解码通过，51 个画面的时间戳一一相同。F 直接使用 C 实帧的相机内参及世界位姿，换算为 Vulkan 世界坐标；两片均为 960×540，水平视场角 75°，跟车到 18° 侧后。[共用相机矩阵](camera.json)

缓存口径为**共用传感器配准缓存热跑、两路场景重新建图**。两次计时均排除预先取得数据及安装软件、准备本地权重的时间。另在本机 CPU 从相机图像、激光点及已解算 OXTS 位姿重建 B 的完整配准缓存，耗时 23.67 s，所有新缓存文件和两路实际使用的缓存逐字节哈希相同。这个公共步骤单列一次，历史下载和原始导航解算的时间未知。

Light 使用 C 的固定 Light 配方。深度模型位于 cuda:0，渲染后端实测为 raster_torch on CUDA。专用 CUDA 内核未加载，模型和 PyTorch 散点渲染在 GPU 上执行。KITTI 读取、点变换适配和 H.264 编码包含 CPU 工作。首图取首个非空可显示场景抵达输出接口的时刻，整图取每组同步几何更新实际返回的时刻。

DIY 使用 F 天空修复版本，重新计算 YOLO 动态掩膜、SegFormer 天空与深度过滤、GPU 融合、动态层及 SPZ。高斯训练 0 步，未复用任何现成地图、影片或优化 checkpoint。最后一次融合发生在离线导出之前，随后用既有原生 Vulkan 查看器加载场景并绘制。首图时间取第一张非空、可读取的指定镜头截图；已计入静态及动态层预加载。独立 NVIDIA DLSS Super Resolution Quality 实际执行，内部 640x360，输出 960x540。两路各自保留原渲染器的车辆、背景和补全方式。

任务提交 `18d40076ee057cc39efda2a0662d7145bea99cfa`，基线 `c35dbffa3a28e55ce5663989fd30a459c32f46ab`。B `03164241e4050752f6aeb2712d595f750f1a6a5f`，C `010c61e9d97a27148e90fc00078ba4f49e6b083a`，F `c4b29eea015c800b22dfd78c5c2223f57b5ec3ed`。Open Reality View `cc9fc1d8308c6a20b905f36d86b42f77a170573f` 按 PolyForm Noncommercial 1.0.0 使用；本报告的 KITTI 衍生画面依 CC BY-NC-SA 3.0 署名分享。[KITTI Raw · Geiger 等](https://www.cvlibs.net/datasets/kitti/raw_data.php) · [Open Reality View 源码与许可](https://github.com/niconielsen32/open-reality-view/tree/cc9fc1d8308c6a20b905f36d86b42f77a170573f)

在本机工作区根目录复跑，使用两个新输出目录。私有环境和已固定的只读源码、权重、数据沿用本轮准备结果。

```powershell
$p=(Resolve-Path compare-private/env/Scripts/python.exe).Path
$src=(Resolve-Path gpu-compare/cfsd/neural-graphics/gpu-compare).Path
& $p -B "$src/start.py" light compare-private compare-private/light-repeat
$env:COMPARE_CAMERAS=(Resolve-Path compare-private/light-repeat/camera.json).Path
& $p -B "$src/start.py" diy compare-private compare-private/diy-repeat
& $p -B "$src/check_pair.py" compare-private/light-repeat compare-private/diy-repeat f-private/kitti-v77/rig compare-private/repeat-timing.json
```
