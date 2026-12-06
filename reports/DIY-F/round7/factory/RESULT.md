[新版原生 MP4](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@698b3fb111fc93823e653dbc74ea800c84a728af/reports/DIY-F/round7/factory/factory-follow-native.mp4) · [新版 DLSS Quality MP4](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@0fe3f7476570ee13b5ced6eae004cec556ac3903/reports/DIY-F/round7/factory/factory-follow-srq.mp4) · [同镜头防抖前后 MP4](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@0fe3f7476570ee13b5ced6eae004cec556ac3903/reports/DIY-F/round7/factory/factory-follow-jitter.mp4)

[首版最佳 MP4](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@ee11782aa859f3fae0892d5d60d7e8b1b2db6a23/reports/DIY-F/round7/factory/factory-best.mp4) · [同机位原生基线与最佳版 MP4](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@ee11782aa859f3fae0892d5d60d7e8b1b2db6a23/reports/DIY-F/round7/factory/factory-comparison.mp4) · [完整训练前原生片](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@e79bcc779060de61717dbb58f2806936136b5ab3/reports/DIY-F/round7/factory/factory-native-baseline.mp4)

# 工厂环视重建 · Windows RTX 5070 Ti Laptop

[双击查看静态地图、切换机位与 DLSS，以及未知区域零训练建图的时延和画面对照](INTERACTIVE.md)

## 追加交付 · 小车防抖和旧片机位

原主片使用原生 1080p。此前同地图验证过 DLSS Quality，木纹在原生版较清楚。本次另出相同新镜头的原生和 DLSS 两条完整视频，可直接比较。两片沿用同一份 750,305 点的静态工厂地图和同一段 14 秒的模拟轨迹。

旧片按 25 fps 移动相机，小车却停在离它最近的 10 Hz 原始曝光上；同一车姿会连续显示两三帧。新版逐帧按相邻模拟位姿计算模型的位置和朝向，也向 DLSS 提供同一时刻的运动数据。右侧参考图仍按真实的模拟传感器频率 10 Hz 更新。车身模型是位姿示意。俯视时，钢轨边上仍能看到重建模糊区。

复用 KITTI 跟车和侧视的相机偏移比例，根据厂房净空缩为原来五分之一。开头从正后方缓转到 18° 侧后，第 7–9 秒保持侧视，最后转到高位俯视。两个输出各 350 帧，均通过逐帧可读性检查。原生内部 1920×1080，GPU 平均 / P95 为 8.03 / 10.19 ms。DLSS Quality 由 NGX 将 1280×720 输出为 1920×1080，平均 / P95 为 7.51 / 9.94 ms。两条片的相机 SHA-256 都是 `63194df674ab822e9943aaf88c4b9f891c44573fdb1fe4b54611a7171a3ffba1`。没有使用帧生成。[三张机位截图](factory-follow-views.jpg)

单独在相同镜头、地图和原生渲染设置下重录了旧的小车更新方式。两侧取相同像素区域、同一播放时刻。第 0.4 至 4.4 秒，逐帧识别橙色车顶中心，计算相邻两次屏幕位移之差的长度。这个量的 P95 从 29.94 像素降到 0.23 像素。同镜头下，修复后的 DLSS 版为 0.25 像素。该指标衡量画面中的小车顿挫，将平滑的跟随运动保留在视频中。[实测数据与三条视频的 SHA-256](follow-measurements.json) · [复跑命令](REPRODUCE.md)

## 首版工厂重建与训练记录

F 从模拟差速小车的相机和激光重建了沿途厂房。14 秒主片含 350 个真实渲染机位，沿车侧后方跟随，展示轨道、木卷筒和对侧窗墙。右侧独立小窗显示同一曝光的原始左前图，主画面保留 1920×1080，带参考栏封装为 2240×1080、25 fps。6 秒对照取自全片 4.00–9.96 秒，左右各显示同一机位的完整视野。橙色小车为位姿示意模型。

**实际输入。** CMU TartanGround `AbandonedFactory2/Data_diff/P1000` 是室内仿真。12 路彩色、12 路轴向真值深度、12 路光心姿态均来自同一轨迹；使用逐帧模拟 32 线激光，保留 100 Hz IMU。27 个包共 9,225,497,718 字节，逐个与数据源 LFS SHA-256 匹配，用时 111.78 秒。融合窗 32.0–50.5 秒，38 次同步曝光、456 张原分辨率 640×640 图像，另有 1,851 个 IMU 时间样本。引用了 1,856,079 个能与相机深度相互验证的激光返回（跨帧累计）。电影窗从 34.0 秒开始，模拟轨迹约 14.38 米，车头累计展开后的朝向范围约 130°，虚拟相机到采样地图表面的最小距离约 0.75 米。[CMU 数据源及许可](https://huggingface.co/datasets/theairlabcmu/TartanGround/blob/388faf9c800568cfc6828fa47e063f8369397eb3/README.md)

**地图和训练。** DIY 的 `load_rig`、反投影和原版体素融合在本机生成 1,382,275 个高斯点，适配、建图及写盘共 16.42 秒。原版 `tools/train_gs.py --kind rig` 以 550,000 点起步，使用完整 640×640 照片，MCMC 上限 800,000 点。单卡完成 30,000 步，墙钟 2,866.43 秒（47 分 46 秒），最终导出 750,305 点。训练期间 PyTorch 记录的峰值已分配显存 1,464,242,688 字节，峰值保留显存 1,732,247,552 字节。

**用未参与建图的图像选版本。** 从六次另外的曝光抽取每次六向左相机，共 36 张，全都未参与建图或训练。用它们的真实仿真光心渲染各地图，对 0.2–32 米内有有效深度的像素统计 PSNR。指标用于评估原相机视角。第三人称镜头没有目标真值图。原训练器另有 48 张留出照片，这批图来自融合窗口，其训练前后 PSNR 为 16.22 → 24.63 dB。

| 地图 | 36 张独立图平均 PSNR | 有效深度像素中渲染透明度超过 0.5 的比例 |
|---|---:|---:|
| 原生融合 | 17.72 dB | 100.00%（四舍五入） |
| 1,000 步 | 22.50 dB | 99.87% |
| 4,000 步 | 25.42 dB | 99.99% |
| 12,000 步 | 26.68 dB | 100.00%（四舍五入） |
| 30,000 步 | 26.98 dB | 99.99% |

本机成片用的完整静态地图保存在工作区的 `f-private/factory/train30000/map.spz`，SHA-256 为 `99a6586817d02eff5dc570379a2b4c4b35eec9f6396f0d75321e6ebc5d223dc7`。可从已有 NVIDIA Vulkan 查看器打开这一个 SPZ 自由移动。要重现成片的相机和示意车，请使用复跑命令加载对应的 `film.vkgs`。

**主片选用 30,000 步原生 1080p。** 在 4.00 秒暂停，木卷筒的板缝、钉帽和木纹在原生版最清楚。DLSS Quality 的板缝仍在，细木纹偏软。到 12.80 秒，训练后能辨认对侧窗框，窗后亮区和垂下的叶片仍模糊。第 4 秒两条钢轨之间近地面的纹理也有拉伸。[三个版本的同位置原尺寸裁图](factory-edges.jpg)

在 4.00–7.00 秒连续跟踪木卷筒上的 16 个纹理点。三个版本各有 16 个点通过前后向光流校验。到 7.00 秒，纹理点与原始融合表面投影的中位偏差依次为 7.42、1.92、1.90 像素。两种训练后显示模式在这段转弯的结果接近。偏差包含光流和融合表面定位误差，这项测量只覆盖被跟踪的可见部分。

| 模式 | 内部渲染 → 输出 | 350 帧 GPU 均值 / P95 | 采集墙钟（含加载、预热、逐帧存图） |
|---|---|---:|---:|
| 原生融合 | 1920×1080 → 1920×1080 | 14.44 / 17.15 ms | 247.33 秒 |
| 训练后原生 | 1920×1080 → 1920×1080 | 10.09 / 12.21 ms | 277.54 秒 |
| 训练后 DLSS Quality | 1280×720 → 1920×1080 | 8.99 / 11.98 ms | 257.20 秒 |

设备为 Windows GeForce RTX 5070 Ti Laptop，驱动 616.64，系统报告显存 12,227 MiB。整卡 1,026 次采样中用量最高 5,146 MiB，含其他桌面进程。两次训练后采集的地图和相机哈希各自相同。SR 日志记录 NGX 创建并成功求值，350 个机位全部返回就绪和 SR 打开，各有一个 GPU 时间样本。实机上 SR 平均每帧节省约 1.11 ms。两条公开视频均完整解码，分别为 350、150 帧，CDN 完整下载的 SHA-256 与本机编码文件一致。

**未完成的作者配方。** Difix 实际执行 0 轮。任务指定复用已有权重，F 的私有缓存和标准 HF 缓存缺少 `nvidia/difix_ref`，私有环境也缺少发布版微调文件 `difix_ft.pt`、`diffusers` 和 `pipeline_difix`。该次训练全部使用真实模拟相机照片。未测试 Difix 对工厂设备的改善或误改。工厂主片未使用帧生成。真实道路 KITTI 为此前独立实验；本轮没有室内实拍、月面或实车结果。

任务提交 `3c0e57c9fb07d1f1acb9a58ef6e2174290f21ee8`，长期基线 `06aef9770cc106b33885f17afbbfb66363abfe7d`，前序 F `0e61cac136ff41a8fd40fee0f758aa92f6241a66`，交付分支 `exec/diy-f-neural-graphics`。可执行文件复用 F 之前的 E/Vulkan 构建。原始 RGB-D、激光、IMU、地图、权重及缓存留在 F 私有目录，视频按 CMU 的 CC BY 4.0 署名。[复跑命令](REPRODUCE.md) · [输入哈希和原生基线](inputs.json) · [渲染时间与成片哈希](measurements.json) · [逐相机留出结果](holdout.json) · [木卷筒连续跟踪数据](reel-tracking.json)
