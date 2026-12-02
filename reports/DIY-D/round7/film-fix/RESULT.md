# KITTI 0009 成片修复入口

任务为 Agent D v7.9 追加项，taskD 提交 `29558ab692501e2af418d4ca3d27f257ffffc35f`，审核基线 `97ef3c48cb1cc4dd1a5719993f14bba46d936777`。接续 D 的 `1d9455a`。下载解压后，使用 F 已有的 51 组融合地图、深度与分割缓存。输出目录独立，原始场景仍可直接回放。[下载修复入口](KITTI-film-fix.zip)

```powershell
# 在解压目录运行
.\Repair-KITTI.cmd 'D:\挑战杯CFSD\f-private'
```

入口先检查公开场景的两个 SHA-256，再选择已有 v7.9 训练成品或 v7.7 融合图。在 F 的 Windows 环境里，它用现有 Vulkan 可执行文件和原始轨迹渲染 2.500 秒侧视的三种组合（静态、当前物体、合成），导出清理后的地图并重复渲染。最终启动作者 Viewer，停在同一侧视时间。地图位于程序打印的新目录下的 `site/trained`，该路径也可以直接传给 E 的 `Open-KITTI.cmd`。原生的六张 PNG、输入输出层哈希、渲染日志在 `evidence`，实际训练步数、逐帧过滤计数在 `site/result.json`。仅修复模式无需 CUDA 训练或下载权重。

## 2.500 秒的实际证据

F 公布的 Native、双线性、DLSS 三栏均有浅色模糊。以 Native 栏去掉 48 像素标题带后的矩形 x=[320,880)、y=[0,265) 为观察区，RGB 最小分量大于 202 且通道极差小于 42 的像素有 120,337 个。用 B 的 51 组原始 KITTI 0009 深度缓存、E 的插值机位和 F 公开的 2.000 秒相机锚点投影，取第 24 组及相邻两组的全部有效深度，不使用分割来缩小范围。在估计地面高度上下各 1 米扫掠且外扩 80 像素后，69,856 个浅色像素（58.05%）仍在这个投影范围外。图中蓝色为可能的当前观测覆盖范围。该结果支持优先检查静态层。最终图层归因需要 F 的 SPZ 消融，深度错误、尺度异常及几何重复各占多少尚未测出。[原图](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/90ef890427d2366f98d8a5b47bcc12a159f2c985/reports/DIY-F/round7/media/compare.png) · [投影图](current-footprint.jpg) · [数值及原图哈希](current-footprint.json)

在解压目录可用下面的参数复算。四个输入依次是 B 的 51 组 rig（含 B 生成的 cache）、F 公开的 compare.png、F 公开的 kitti-0009-static-srq.vkgs，以及 E 固定版本的 trajectory.py。[B 0316424](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/03164241e4050752f6aeb2712d595f750f1a6a5f/cfsd/sensors/kitti_multisensor.py) · [F 固定相机](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/024fba6cf90cc993dafbc5914028d81639f06ecb/reports/DIY-F/round7/kitti-0009-static-srq.vkgs) · [E a65f32e](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/a65f32eced306e61dcff30820d2a21ce9776e7b8/cfsd/viewer/native/trajectory.py)

```text
python probe_footprint.py kitti-v77/rig compare.png kitti-0009-static-srq.vkgs trajectory.py evidence
```

## 地图处理与回归

按曝光位姿投影 Velodyne 实测、灰度双目深度和彩色图动态掩码，两台相机每组最多投一票。深度边缘的无支撑点须有前景与激光自由空间矛盾才删除。跨曝光与动态掩码深度一致、又缺乏背景支持的重复点从静态层剔除。深度边缘异常大椭球只在无激光支持且确有自由空间矛盾时限缩。可靠车辆由作者跟踪器提议，通过连续性、重叠和支持数检查后用上游对象局部坐标更新、当前姿态回投及历史截断。轨迹弱或不在场时仅保留当前观测。上游 `stream_map.py` 按固定版本直接调用 `update_objects`、经 `gather` 调用的 `_objects_at` 和邻域判断 `_dense`。[上游与许可](https://github.com/niconielsen32/open-reality-view/tree/cc9fc1d8308c6a20b905f36d86b42f77a170573f)

解压交付 ZIP 的 CPU 回归使用真实 51 组位姿、图像、深度及激光，按固定间隔抽样的 24,528 个点，测试矩形掩码替代 F 私有分割。实际写出 51 个对象 SPZ 和一份 24,059 点的静态 SPZ；13,603 个具有非动态激光支持的点全部保留。自由空间拒绝 132 个，动态重复 360 个，两类重叠 23 个。重复运行复用同一输出。稀疏测试对象没有形成车辆候选，作者跟踪器记录 `ValueError: need at least one array to concatenate` 后按当帧回退。另以九帧已知运动检查局部融合，前两帧回退、后七帧各输出一个可靠实例，轨迹消失后仅显示当帧。E 的直接入口已从同一份测试导出生成 `drive.vkgs`。这些数字是导出和跟踪回归，真实地图中的路缘、细杆、车辆保留率及修复前后画面待测。

## 当前阻塞

检查到的 F 分支为 `024fba6cf90cc993dafbc5914028d81639f06ecb`，公开了实机成片与合成原图。其源地图目标 SHA-256 为 `e160269e99f67ebf21bfc47ac1c0ad4f5bc355eead17916e4bfe77c2d7753a0e`，时间线为 `9324fbb1a3dd75f7fb9061d59564f678f93d9ec0fde92dfa858c49856fbf48a8`。该提交的文件树没有这份私有归档。云端实测训练 0 步。修复后 5070 Ti 视频、正式地图的六幅分层图及同机位画质验收仍待这份输入或 F 在本机运行。[F 结果](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/024fba6cf90cc993dafbc5914028d81639f06ecb/reports/DIY-F/round7/RESULT.md)

```text
git show 024fba6:kitti-v77/site/color/static.spz
fatal: path 'kitti-v77/site/color/static.spz' does not exist in '024fba6'
```

原始道路观测与派生图依据 KITTI CC BY-NC-SA 3.0，作者为 Andreas Geiger 等。原图取自 F 实机渲染。ZIP 含对照裁片，上游复用文件同时附原许可和署名。[KITTI Raw](https://www.cvlibs.net/datasets/kitti/raw_data.php) · [KITTI 许可](https://creativecommons.org/licenses/by-nc-sa/3.0/)
