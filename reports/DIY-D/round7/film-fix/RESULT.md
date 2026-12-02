# KITTI 0009 成片修复入口

F 的正常速度并排录像已公开，左为原地图，右为天空过滤后的地图，均为 DLSS Quality。D 已从直链下载并完整解码。原速度 30 fps，共 29 帧，单栏 1280×720。[播放实机对照 MP4](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@9769dc1ae1ffabd5c80075d0e68ffc107c5e0777/reports/DIY-F/round7/media/KITTI-0009-sky-repair-1x.mp4) · [查看 2.500 秒原尺寸对照](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@9769dc1ae1ffabd5c80075d0e68ffc107c5e0777/reports/DIY-F/round7/media/KITTI-0009-sky-repair-2p5.jpg)

同一侧视机位上方浅色块明显缩小，红车和后方建筑露出。固定矩形内浅色像素 **120,527 → 4,012（减少 96.67%）**。在整个片段中，29 帧有 25 帧的同一屏幕矩形计数减少，其余 4 帧计数增加；运动机位使该矩形覆盖的实体发生变化。为确认两次成片时间对齐，旧三栏原图 DLSS 栏对新图左栏的全图 RGB 平均绝对差为 0.594/255。右侧红车局部满足红色阈值的像素由 0 增至 1,087，近处道路抽取区域有 92.50% 的像素三通道变化均不超过 8/255。这些读数描述可见性和局部画面稳定性；车辆的三维保留率、细杆完整性及路面时域闪烁仍待实物测量。[逐帧数据、ROI 与媒体哈希](f-film.json) · [复测脚本](verify_film.py)

```text
python verify_film.py compare.png KITTI-0009-sky-repair-2p5.jpg KITTI-0009-sky-repair-1x.mp4
```

任务为 Agent D v7.9 追加项，taskD 提交 `29558ab692501e2af418d4ca3d27f257ffffc35f`，审核基线 `97ef3c48cb1cc4dd1a5719993f14bba46d936777`。接续 D 的 `1d9455a`。下载解压后，使用 F 已有的 51 组融合地图、深度与分割缓存。输出目录独立，原始场景仍可直接回放。[下载修复入口](KITTI-film-fix.zip)

```powershell
# 在解压目录运行
.\Repair-KITTI.cmd 'D:\挑战杯CFSD\f-private'
```

入口先检查公开场景的两个 SHA-256，再选择已有 v7.9 训练成品或 v7.7 融合图。在 F 的 Windows 环境里，它用现有 Vulkan 可执行文件和原始轨迹渲染 2.500 秒侧视的三种组合（静态、当前物体、合成），导出清理后的地图并重复渲染。最终启动作者 Viewer，停在同一侧视时间。地图位于程序打印的新目录下的 `site/trained`，该路径也可以直接传给 E 的 `Open-KITTI.cmd`。原生的六张 PNG、输入输出层哈希、渲染日志在 `evidence`，实际训练步数、逐帧过滤计数在 `site/result.json`。仅修复模式无需 CUDA 训练或下载权重。

F 的天空过滤地图若已在本机导出，可将这份静态 SPZ 作为第二个参数传给同一个命令。入口校验其点坐标为原版融合图的子集，复用已剔除的天空点，并保护具备非动态激光实测支持的点；已有训练成品只转移紧邻被剔除种子且远离保留表面的无测距点。输出记录参考地图哈希与实际转移的点数。省略第二个参数时执行激光、动态掩码与邻域清理。F 视频展示其本机天空过滤流程，D 的附加导出效果单独验收。

```powershell
.\Repair-KITTI.cmd 'D:\挑战杯CFSD\f-private' '实际的天空过滤后静态地图路径.spz'
```

## 2.500 秒的原始传感器投影

F 公布的 Native、双线性、DLSS 三栏均有浅色模糊。以 Native 栏去掉 48 像素标题带后的矩形 x=[320,880)、y=[0,265) 为观察区，RGB 最小分量大于 202 且通道极差小于 42 的像素有 120,337 个。用 B 的 51 组原始 KITTI 0009 深度缓存、E 的插值机位和 F 公开的 2.000 秒相机锚点投影，取第 24 组及相邻两组的全部有效深度，不使用分割来缩小范围。在估计地面高度上下各 1 米扫掠且外扩 80 像素后，69,856 个浅色像素（58.05%）仍在这个投影范围外。图中蓝色为可能的当前观测覆盖范围。该结果支持优先检查静态层。F 随后发布的去天空修复恢复了被遮挡区域；各个静态点与当前物体对原片的直接贡献仍需分层实物核验。[原图](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/90ef890427d2366f98d8a5b47bcc12a159f2c985/reports/DIY-F/round7/media/compare.png) · [投影图](current-footprint.jpg) · [数值及原图哈希](current-footprint.json)

在解压目录可用下面的参数复算。四个输入依次是 B 的 51 组 rig（含 B 生成的 cache）、F 公开的 compare.png、F 公开的 kitti-0009-static-srq.vkgs，以及 E 固定版本的 trajectory.py。[B 0316424](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/03164241e4050752f6aeb2712d595f750f1a6a5f/cfsd/sensors/kitti_multisensor.py) · [F 固定相机](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/024fba6cf90cc993dafbc5914028d81639f06ecb/reports/DIY-F/round7/kitti-0009-static-srq.vkgs) · [E a65f32e](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/a65f32eced306e61dcff30820d2a21ce9776e7b8/cfsd/viewer/native/trajectory.py)

```text
python probe_footprint.py kitti-v77/rig compare.png kitti-0009-static-srq.vkgs trajectory.py evidence
```

## 地图处理与回归

按曝光位姿投影 Velodyne 实测、灰度双目深度和彩色图动态掩码，两台相机每组最多投一票。深度边缘的无支撑点须有前景与激光自由空间矛盾才删除。跨曝光与动态掩码深度一致、又缺乏背景支持的重复点从静态层剔除。深度边缘异常大椭球只在无激光支持且确有自由空间矛盾时限缩。可靠车辆由作者跟踪器提议，通过连续性、重叠和支持数检查后用上游对象局部坐标更新、当前姿态回投及历史截断。轨迹弱或不在场时仅保留当前观测。上游 `stream_map.py` 按固定版本直接调用 `update_objects`、经 `gather` 调用的 `_objects_at` 和邻域判断 `_dense`。[上游与许可](https://github.com/niconielsen32/open-reality-view/tree/cc9fc1d8308c6a20b905f36d86b42f77a170573f)

解压交付 ZIP 的 CPU 回归使用真实 51 组位姿、图像、深度及激光，按固定间隔抽样的 24,528 个点，测试矩形掩码替代 F 私有分割。实际写出 51 个对象 SPZ 和一份 24,059 点的静态 SPZ；13,603 个具有非动态激光支持的点全部保留。自由空间拒绝 132 个，动态重复 360 个，两类重叠 23 个。重复运行复用同一输出。稀疏测试对象没有形成车辆候选，作者跟踪器记录 `ValueError: need at least one array to concatenate` 后按当帧回退。另以九帧已知运动检查局部融合，前两帧回退、后七帧各输出一个可靠实例，轨迹消失后仅显示当帧。E 的直接入口已从同一份测试导出生成 `drive.vkgs`。这些数字是导出和跟踪回归，真实地图中的路缘、细杆、车辆保留率及修复前后画面待测。

CPU 回归输入为 B `03164241e4050752f6aeb2712d595f750f1a6a5f` 构建的 rig，作者检出 `f85a15bfb09632c1699358f60fde584cc8795bbe`。对最新 E `35ee3f3fcda7cd552afad8f63aeaaebaa53a9fb8` 的原生工程打包也已实跑。测试用静态 SPZ、时间线、E 工程的 SHA-256 依次为 `30f01359da4b789228c7633947f7b0a8efedb28e3415e2ff64421cdfb1e1b178`、`efd5173ef34533e366cda1af8802942fc95965b8c982b503c709ad9a7009bf13`、`d47622d43a0e69e7434861f0bf20fa1335b692a9ba6fbb59fdc9a934dae9cc6f`。测试物体层保留 1,195 / 1,225 点。下面的 Linux 命令使用临时目录，最后一次输入为 E 解压后含 vk_sr 的目录。[回归脚本](cpu_regression.py)

```text
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 python cpu_regression.py B-rig author-checkout extracted-D-ZIP extracted-E-ZIP
```

## 可复验范围

F 的最新实机媒体固定于 `9769dc1ae1ffabd5c80075d0e68ffc107c5e0777`。由该提交公开的 MP4 SHA-256 为 `404d9c6149d48c52ef540b7105ad92c899a5fedb4fa578ee655bb15da6181283`。新旧画面对照已实测；D 私有 CPU 尚未取得 F 的正式静态 SPZ、动态 SPZ 或分层原图。其原地图目标 SHA-256 为 `e160269e99f67ebf21bfc47ac1c0ad4f5bc355eead17916e4bfe77c2d7753a0e`，时间线为 `9324fbb1a3dd75f7fb9061d59564f678f93d9ec0fde92dfa858c49856fbf48a8`。D 实测训练 0 步。公开媒体可验证天空过滤方案对成片的变化，D 导出在同一 5070 Ti 上的额外收益及实物分层计数待测。[F 发布提交](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/commit/9769dc1ae1ffabd5c80075d0e68ffc107c5e0777)

```text
git show 9769dc1:kitti-v77/site/color/static.spz
fatal: path 'kitti-v77/site/color/static.spz' does not exist in '9769dc1'
```

原始道路观测与派生图依据 KITTI CC BY-NC-SA 3.0，作者为 Andreas Geiger 等。原图取自 F 实机渲染。ZIP 含对照裁片，上游复用文件同时附原许可和署名。[KITTI Raw](https://www.cvlibs.net/datasets/kitti/raw_data.php) · [KITTI 许可](https://creativecommons.org/licenses/by-nc-sa/3.0/)
