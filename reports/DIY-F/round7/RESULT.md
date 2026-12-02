# KITTI Raw 0009 本机地图与原生显示

**[播放已展示的三路实机视频](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@90ef890427d2366f98d8a5b47bcc12a159f2c985/reports/DIY-F/round7/media/KITTI-0009-SRQ.mp4)** · [打开同机位原图](media/compare.png) · [从 GitHub 下载原视频](https://raw.githubusercontent.com/tsihaolan-bit/diy-tesla-fsd-reality-view/90ef890427d2366f98d8a5b47bcc12a159f2c985/reports/DIY-F/round7/media/KITTI-0009-SRQ.mp4)

从左到右为原生、双线性放大、独立 DLSS Super Resolution Quality。每路输出 1280×720，后两路输入 853×480；并排视频含标签为 3840×768，15 fps 半速播放，地图训练 0 步。两份媒体与此前本机展示的 SHA256 一致。源数据为 Geiger 等人的 KITTI Raw 2011_09_26_drive_0009_sync，衍生画面按 [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/) 分享。[KITTI 来源与署名](https://www.cvlibs.net/datasets/kitti/)

## v7.7 · 51 组探索记录与可回溯静态地图

任务 `DIY-P0-F-007`，任务提交 `0f2c7f4ff8a4aa9292a2fc5f970d7dd8ca330baa`，开发基线 `06aef9770cc106b33885f17afbbfb66363abfe7d`。**实测通过**。51 组原始观测生成 1,480,766 个静态彩色融合点，原版分割、融合和 SPZ 导出合计 20.14 秒（不含数据预处理）。梯度训练 0 步。51 个时刻的物体层另存。地图可在传感器停止后重新打开、平移、绕看和自由移动。保留早期 41 组归档。

[打开 51 组归档](http://127.0.0.1:8765/archive51/?survey=dfa709bcb24de78fee12fa6ca0758ed785d7769a8cd816d70c4a37c1d002336a) · [各版本点数、SHA、截止时刻](archive51.json) · [41 组旧归档](http://127.0.0.1:8765/archive/)

这是 KITTI Raw 公路实录 `2011_09_26_drive_0009_sync`。左右彩色相机提供表面颜色，黑白双目补充深度，Velodyne 提供实测距离，OXTS 插值提供各传感器曝光位姿。B 的固定代码 `03164241e4050752f6aeb2712d595f750f1a6a5f` 在本机生成 51 组输入。镜像提交 `00bc059cab648642c9862d2070f3069460d6c45e`。KITTI CC BY-NC-SA 3.0，原始媒体留本地。[KITTI 数据集](https://www.cvlibs.net/datasets/kitti/raw_data.php) · [输入适配器](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/03164241e4050752f6aeb2712d595f750f1a6a5f/cfsd/sensors/kitti_multisensor.py)

七个历史截面分别使用前 8、16、24、32、40、48、51 次扫描，最后一份保留 148,293 个反复测得的激光体素。入图要求至少三次扫描命中同一 16 cm 体素，首末间隔至少四个扫描索引；排除彩色相机识别的车辆等动态掩膜，视野外使用激光反射强度。停留物体可能残留，遮挡后方保留空缺。完整图另外使用原版融合器的双目稠密表面，两个版本的点数口径分别记录。归档用内容 SHA 命名；页面的分享链接绑定归档和地图两个 SHA。浏览器禁用外网请求后实测能打开、切换历史、俯视、平移并重开原历史版本。

| 文件 | SHA256 |
|---|---|
| B 输入包的 SHA256SUMS | `edc38b6344077ef18a380a1291c022a8baa9a667b8bd5b7e7ac06b35aa1866ae` |
| 原版导出 static.spz | `e160269e99f67ebf21bfc47ac1c0ad4f5bc355eead17916e4bfe77c2d7753a0e` |
| 原版 timeline.json | `9324fbb1a3dd75f7fb9061d59564f678f93d9ec0fde92dfa858c49856fbf48a8` |
| E 原生渲染交付生成的 replay.json | `a6a4c4b12a9bf89a5bd6df27151e13953fbe6abbd09cfdfda9f30c7ec0ec342c` |

从项目根运行以下 PowerShell。复建时为 `$W` 选择新目录，并将上述 B 提交的 `cfsd/sensors` 准备在 `$W/b/cfsd/sensors`。私有模型和 Python 沿用上一轮。站点使用早期归档中离线保存的 Three.js 和 Spark 文件。

```powershell
$Old = (Resolve-Path 'f-private/kitti-v75').Path
$W = (Resolve-Path 'f-private/kitti-v77').Path
$F = (Resolve-Path 'agent-f/cfsd/neural-graphics').Path
$P = "$Old/env/Scripts/python.exe"
& $P -B "$F/kitti0009_all.py" $Old $W
Copy-Item "$W/rig/cache" "$W/cache" -Recurse
Push-Location $W
& $P -B "$Old/diy/run.py" rig --rig rig --model S --depth-w 768 --max-depth 35 --device cuda --fuse-device cuda --memory fuse --voxel 0.08 --segment 1 --seg-model "$Old/yolo11x-seg.pt" --static points --live none --views none --cache cache --bundle bundle --out out
& $P -B "$Old/diy/tools/export_web3d.py" bundle site/color
& $P -B "$F/kitti0009_archive.py" $W --diy "$Old/diy"
& $P -B "$F/archive_vendor.py" "$W/site/archive/vendor"
& $P -B "$Old/E/bind.py" site/color native --stage untrained
Pop-Location
```

单独重开此归档：`& $P -m http.server 8767 --bind 127.0.0.1 --directory "$W/site"`，然后访问 [独立归档入口](http://127.0.0.1:8767/archive/)。本轮室内和合成场景未测。

## v7.7 · 独立 DLSS Super Resolution Quality

**实测通过**。51 组新版公路地图已进入本机 Vulkan 管线。NGX 打印 `Created NGX SuperSampling Quality 853x480 -> 1280x720` 和 `NGX SuperSampling Quality evaluation succeeded (reset=1)`。侧视同机位原生和 SR 输出均为 1280×720，保存的 SR 输入、深度和运动缓冲为 853×480。首次静态地图结果见 F 提交 `9a86e44`。地图与物体绑定复用 E `a65f32eced306e61dcff30820d2a21ce9776e7b8` 的 bind.py 和 trajectory.py。此次 F 本机编译并运行独立 SR；此前的 RR 记录保留在下文。

从 NVIDIA `d9253468591e03ede90ee519d81d500f444362ef` 及其 `nvpro_core2` 子模块 `eb7c2f25859b0ff279e3bbd8376a8418528da556` 构建。DLSS SDK 为 310.5.0，`c653f2eafe2297dece8c8f76af39f73cf39f1bac`。Vulkan SDK 1.4.363.1、Slang 2026.8、MSVC 14.44.35207、Windows SDK 10.0.26100、NVIDIA 驱动 616.64。MSVC 和两个 SDK 均私有解包。采用源代码补丁和子进程环境设置。原版 Demo、系统级工具链、驱动保持原状。SDK、输入照片和场景均留本机。[渲染器补丁](../../../cfsd/neural-graphics/vk-dlss-sr-quality.patch) · [离线查看器依赖与校验值](../../../cfsd/neural-graphics/archive_vendor.json)

上游的 Apache-2.0 代码修改涉及 DLSS wrapper/denoiser、gaussian_splatting 的参数和 GPU 计时、以及 vrdx CMake 相对路径。国内 Windows 中文目录遇到 Slang 输出文件路径错误，修复为相对路径。MSVC 链接响应文件采用带 BOM 的 UTF-16LE，修复链接器对绝对路径的解码错误。上游第三方各自的许可证仍适用。NGX DLL 沿用 NVIDIA 官方 Windows 样例运行时；独立 SR 选择 SuperSampling 和 MaxQuality，记录创建及首次评估返回值。

复跑时先在隔离的上游源码检出应用补丁，配置 CMake 的 `-DUSE_DLSS=ON -DDISABLE_DEFAULT_SCENE=ON -DCMAKE_BUILD_TYPE=Release`。若工具链是私有解包版，为子进程提供 `INCLUDE`、`LIB`、`PATH`、`VULKAN_SDK` 和 `-DDLSS_ROOT_OVERRIDE=<NGX SDK>`。中文路径可指定 `-DCMAKE_CXX_LINKER_LAUNCHER=<python>;<msvc_link_unicode.py>`。编译目标 `vk_gaussian_splatting`。本机已有成品：

```powershell
$Exe = "$Old/sr-work/_bin/Release/vk_gaussian_splatting.exe"
& $P -B "$F/kitti0009_srq.py" "$W/native" "$W/replay-new" $Exe --count 45
$Encoder = (Get-ChildItem "$W/encoding" -Recurse -Filter 'ffmpeg*.exe')[0].FullName
& $P -B "$F/kitti0009_compare.py" "$W/replay-new" $Encoder
```

单独漫游静态地图时，将 [原生静态地图工程](kitti-0009-static-srq.vkgs) 放入 E 生成的 native 目录，旁边保留 assets 文件夹。本机已经放好。工程只引用哈希为 `e160269e…753a0e` 的永久地图，预置全景、俯视、侧面三个相机，采用独立 SR Quality。浏览器入口负责历史版本回溯，原生 Vulkan 入口负责 SR 显示。

该单层工程另行完成一次本机 headless Vulkan 验证，NGX 创建、评估均成功，输出可见的 1280×720 地图全景。桌面窗口中的手动交互未单测，自由移动已在地图库浏览器中实际操作。[全景与运行记录哈希](static-srq51.json)

```powershell
Push-Location $W
& $Exe --size 1280 720 --inputProject native/kitti-0009-static-srq.vkgs
Pop-Location
```

### 实际运动画面和 GPU 帧时间

在同一张 51 组地图、相同侧视相机轨迹和相同物体层上跑了三次 Vulkan hybrid-3dgs（pipeline 3）。固定 1280×720 输出，逐次渲染 45 帧；静态实例常驻，按传感器曝光切换对应动态实例。两条低分辨率分支共享相同的输入尺寸、相机和曝光，普通放大使用 Vulkan 的线性过滤，SR 分支实际调用 NGX。线性分支使用同一套 guide 的生成路径，因此下表不能直接分离出两种放大算法本身的耗时。

| 实测模式 | 渲染 → 输出 | GPU 均值 | P50 | P95 |
|---|---|---:|---:|---:|
| 原生 | 1280×720 → 1280×720 | 22.10 ms | 21.87 ms | 26.56 ms |
| 普通双线性 | 853×480 → 1280×720 | 15.02 ms | 14.86 ms | 18.01 ms |
| DLSS SR Quality | 853×480 → 1280×720 | 13.52 ms | 13.06 ms | 17.58 ms |

统计和并排视频都取 2.033–2.967 秒，同组 29 帧。首测以 `--load-frames 2` 启动，项目的物体文件仍在异步装载，因此舍弃前 16 帧，覆盖最后一次资产加载及随后的历史预热；默认复跑命令增加了初始加载帧数。三种模式均用 Vulkan 时间戳包围 onRender，从渲染开始至色调映射、辅助图层等本帧 GPU 工作结束。截图读回和视频编码在区间之外。本次是单轮、固定顺序、笔记本动态功耗，未测独立放大器耗时、显示 FPS、峰值显存和操作到显示的延迟。轨迹采样为 30 Hz，物体曝光约 10 Hz，视频用 15 fps 半速呈现。H.264 已解码验证，3840×768、29 帧、1.93 秒。

**画质观察**。同镜头可见路侧树、部分路面和车辆颜色，侧视近景有明显白色块状表面和空洞，三路都存在。普通放大和 SR 的细节有差别，当前区间无法可靠辨认连续标线或分离车尾与背景，故标线闪烁改善和车尾拖影改善均未能判定。动态物体是逐曝光重采样的 SPZ，缺少跨曝光的车体表面对应。没有这个侧视机位的实拍真值。帧生成与多帧生成未测。

本机 `f-private/kitti-v77/compare51` 保存三路原始 PNG、compare.cfg、renderer.log、逐帧时间、并排视频和完整截图。视频 `KITTI-0009-SRQ.mp4` 为 2,393,163 字节；SHA256 `9232e8a0c89cab3b35c9de8c238bcb5ece3076b5ecd858b383516c2cc6d3826e`。静态地图库的全景、俯视和全周激光图保存在私有工作目录下的 dense-wide.png、dense-top.png、lidar-wide.png。[输入输出哈希与汇总](srq51.json) · [每帧 PNG 哈希与 GPU 时间](srq51-frames.json)

## v7.6 · 41 组原始实验

Agent F，DIY-P0-F-007 v7.6。Windows RTX 5070 Ti Laptop 已用原版 DIY 建出可打开的道路地图。首图用 41 张 CAM02 彩色照片。随后按负责人要求加入 CAM03 彩色、CAM00/01 黑白、Velodyne 和 OXTS，并用两台彩色相机恢复表面颜色。当前地图训练步数为 **0**。深度推理、动态分割、建图、车辆轨迹处理与画面渲染均有本地实物。高斯梯度训练在首次光栅化时中断。

## 打开本机地图

私有工作目录为 `D:\挑战杯CFSD\f-private\kitti-v75`。服务从此目录的 site 启动。完整回放需要静态 SPZ、时间线及其引用的物体与照片。

```powershell
Set-Location 'D:\挑战杯CFSD\f-private\kitti-v75'
& env\Scripts\python.exe -m http.server 8765 --bind 127.0.0.1 --directory site
```

[左相机首图](http://127.0.0.1:8765/viewer3d.html?d=fusion&t=2&view=side&play=0&dpr=1&car=0) · [四台相机](http://127.0.0.1:8765/viewer3d.html?d=four-locked&t=2&view=side&play=0&dpr=1&car=0) · [全传感器](http://127.0.0.1:8765/viewer3d.html?d=surround-locked&t=2&view=side&play=0&dpr=1&car=0) · [全传感器原片补色](http://127.0.0.1:8765/viewer3d.html?d=color-locked&t=2&view=side&play=0&dpr=1&car=0) · [车辆处理版](http://127.0.0.1:8765/viewer3d.html?d=traffic-locked&t=2&view=side&play=0&dpr=1&car=0)

切换跟随相机使用 `view=tesla`。原版 Viewer 的 Chrome WebGL2 实测为 ANGLE D3D11，1280×720、DPR 1、暂停在第 2.000 秒。用于图像对比的时间、车辆姿态和相机参考地面高度固定为同一左相机时间线。可看本地 `side-comparison.jpg` 和 `colour-before-after.jpg`。实际点表示车辆和环境，自车显示用原版简化模型。前视小窗保留真实照片。

| 私有目录 | 静态高斯 | 实际来源 |
|---|---:|---|
| site/fusion | 606,217 | 左彩色相机、OXTS、Depth Pro 2-L、YOLO |
| site/four | 1,308,391 | 四台已标定相机各 41 张，均实际推理深度和掩码 |
| site/lidar | 1,280,488 | 四相机深度图在有实测支持的位置使用 Velodyne 光轴距离 |
| site/surround-locked | 1,340,856 | 另加入相机视场外重复观测到的 60,368 个雷达体素 |
| site/color-locked | 1,340,856 | 用 82 张左右彩照重新采样静态与逐帧物体颜色，静态坐标、权重和尺度逐元素相等 |

首图深度 6.38 秒，掩码 1.9 秒，动态像素占 14.2%。原配方在两项完成后因预览器依赖 nvdiffrast 缺失退出。复用这次刚生成的缓存，把无窗口预览设为 points/none，保留 YOLO 物体分离和 fuse 建图。三次进程墙钟合计 25.30 秒（19.45 + 4.32 + 1.53），不含依赖下载及操作间隔。41 个输入时刻各有物体层。四相机冷缓存融合至 SPZ 为 59.73 秒。激光替换后复用缓存融合至 SPZ 为 8.37 秒；两数均含进程和导出，不是 GPU 帧时间。

雷达距相机 1–35 m 的最近回波写入对应像素。四路共替换 2,473,007 个相机像素观测，同一雷达点可出现在多个相机。视场外扩展使用单扫一个样本、16 cm 体素、至少三次返回、跨至少四个样本序号的条件。未逐点运动补偿。补色按标定和位姿将点投进彩色原片，检查光轴深度、动静掩码及遮挡一致性。1,269,164 个静态点和 738,901 个逐帧物体点取得可用彩色观测。其余保留原值。灰色激光面、遮挡边缘散点和缺面仍可见。

车辆处理在独立副本运行。左相机版检出两辆停放车、一辆移动车，照片核验保留三个候选。全传感器版原版核验日志记录六个待判候选中保留四个，另有按轨迹对齐、重叠移除和残点清理；候选数不等同于真值车辆数。车辆模板版与逐帧点层版分别保存。

## 数据与跨组输入

- 任务提交 `c69f78f10b5c5102c7f72e0d25d81b46e44136df`，F 审核基线 `06aef9770cc106b33885f17afbbfb66363abfe7d`。原版 DIY `f85a15bfb09632c1699358f60fde584cc8795bbe`。复用 run.py、rv、tools/train_gs.py、track_objects.py、verify_tracks.py、clean_rest.py、export_web3d.py、viewer/viewer3d.html 及原版车模。未编辑上游源文件。
- B `51d306c9edbbcd811ca4d123d21ba2d20f81d299`。KITTI Raw 2011_09_26_drive_0009_sync；真实道路，传感器为已校正的彩色／单色相机、Velodyne HDL-64E、OXTS GPS/IMU。随数据标定、原始曝光时间、同号 OXTS 米制位姿。CAM02 的 41 张 PNG 与曝光逐项匹配 D 的 input-fixed.json，CAM03 的 41 张 PNG 匹配 B 的公开逐张哈希。其余 10 个时间编号未入图。加入右图后，这 41 张右图不再是独立评测。无室内或合成数据。[KITTI 许可 CC BY-NC-SA 3.0](https://www.cvlibs.net/datasets/kitti/) · [固定镜像](https://github.com/aziz-hamadi/3D-scene-reconstruction-using-camera-Lidar-with-KITTI-dataset/tree/00bc059cab648642c9862d2070f3069460d6c45e/KITTI_SAMPLE/RAW/2011_09_26)
- D 早期位姿/像素交接 `94a4f88c50db2202fc04ac2d46a81b2b41d08d98`，原版配方交接 `6865c3de31995aa09d79a83853e1160f86147681`。本机 B observed 索引为 `6addcfa3525d6cde18751b484e65eb2c5007480d45d8cc8cfc64519985857c2d`，与发布的 `d6c06843…` 不同。原版 B 封装器确实拒绝了它。F Windows 适配用同一批原始观测构建整数中心 Rig，rig.json 为 `d247f02c9ad2921fedb9343d521be7f6e52b837f19b9ad324ac8c68d18486b06`。与 D 发布的保留五位小数的 41 个车身矩阵最大元素差 0.000004984，未声称 B 的整个 Linux 包逐字节复现。D 的正式训练配方还要求半整数中心训练 Rig、30,000 步和两轮 Difix。
- E 首次真实 Vulkan 交接 `1ef782815d20add5dc91e8b1990b1c9ffef18c7c`，左图静态 SPZ `76ef12259df15d62a1d57319835706c9e491872f426b2ccfe24eda5be1553fdb`，replay `78fe9a979bd15075440a1206cf3eed18b5d649fa3511ac5967de913b5f44afea`。实际 Vulkan 日志读取 606,217 个静态高斯及当前层。后续 E `a65f32eced306e61dcff30820d2a21ce9776e7b8` 的 bind.py、trajectory.py 生成 82 个曝光工程、2 个插值交接机位及连续轨迹。补色前全传感器 SPZ 为 `8279633aa8cbd62c65560df1bafb286423bf870021538a98f538f27100f37c0f`，补色后为 `aaf7ab49b158102d5b0d98e2f9cdd066d5b982b45c4af420df0f7fd57eab250f`，补色后 replay 为 `16fa10b6033d5d51ae373e36506d7affefd18aa0eda459ffd8eae302bd9c78cc`。

## 本机复跑

在分支根目录运行。W 是新建的私有工作目录。使用完整的本机现有目录时只需运行上方查看命令。全量复跑先将两份固定源码解包至 W/diy 和 W/b，B 需 cfsd/sensors。将 D 的 input-fixed.json、geometry-fixed/timeline.json 依次保存为 W/D-input.json、W/D-timeline.json，B 的 KITTI-HASHES.json 保存为 W/B-hashes.json。源文件来自上节指定提交。W/env 内使用 CUDA PyTorch 2.12.1+cu130、OpenCV、Pillow、NumPy、SciPy、Ultralytics、Apple Depth Pro 2。W/hf 缓存 Apple L、focal 及 NVIDIA SegFormer-B3，W/yolo11x-seg.pt 用 Ultralytics 官方权重；W/site 下复制原版 viewer3d.html 和 assets。代码沿用原上游和模型各自许可，仓库只提交 F 适配器与报告。

```powershell
$W = 'D:\挑战杯CFSD\f-private\kitti-v75'
$F = (Resolve-Path 'cfsd/neural-graphics').Path
$P = "$W\env\Scripts\python.exe"
$env:OPENBLAS_NUM_THREADS = '1'
& $P -B "$F/kitti0009_observed.py" $W
& $P -B "$F/kitti0009_windows_rig.py" $W
& "$F/kitti0009_first.ps1" -Work $W -Mode bundle
& $P -B "$W/diy/tools/export_web3d.py" "$W/bundle" "$W/site/fusion"
& $P -B "$F/kitti0009_sensors.py" $W stereo
& $P -B "$F/kitti0009_sensors.py" $W four
& "$F/kitti0009_fuse.ps1" -Work $W -Mode four
& $P -B "$F/kitti0009_sensors.py" $W lidar
& "$F/kitti0009_fuse.ps1" -Work $W -Mode lidar
& $P -B "$F/kitti0009_surround.py" $W
& $P -B "$W/diy/tools/export_web3d.py" "$W/bundle-surround" "$W/site/surround"
& $P -B "$F/kitti0009_color.py" $W
& $P -B "$W/diy/tools/export_web3d.py" "$W/bundle-color" "$W/site/color"
& $P -B "$F/kitti0009_lock_views.py" "$W/site" four surround color
```

## 验收缺口

**训练实测失败。** 原版 train_gs.py 加载了 41 张照片并完成分割（29 秒）。本机限定 1,500 步、120,000 点、0 轮 Difix 的独立试跑在第一次 gsplat CUDA 光栅化前退出，累计完成的优化步数为 0。PyPI gsplat 1.5.3 缺少匹配本机的预编译 csrc，JIT 尝试中出现 PyTorch 私有接口签名差异，最终 `where cl` 返回 1。未安装系统级 C++ Build Tools。D 的正式两轮配方另需 NVIDIA difix_ref 核心权重 5,164,040,420 字节及作者约 1.7 GB 权重，加上已使用的模型超过本轮 8 GB 下载额度。[gsplat 官方 Windows 构建说明](https://github.com/nerfstudio-project/gsplat/blob/main/docs/INSTALL_WIN.md)

**原生渲染已出图。** NVIDIA 官方 Windows 包 vkgs-2026.2.12 的 ZIP SHA-256 为 `8f2c145bd26879ef3c8648e63d5cd57166aff88a83d936dfaab9ecb46eccac8c`。全传感器补色前地图的同机位有 1920×1080 光栅原生、1280×720 光栅输入双线性放大、1280×720 混合渲染 RR 开关图。E 工程包含静态层和当前物体层；原版网页的自车、轨迹带和背景合成不在该工程中。GPU 时间 P50/P95、动态层跨帧运动和车尾拖影尚无可引用结果。

**独立 DLSS SR Quality 尚未实测通过。** 现有可执行程序公开的是 DLSS Denoiser 开关；源码复用 NGX 的 DLSSD 创建/评估入口。单独的 SR 需要相应的 NGX 创建/评估、匹配的颜色/深度/运动矢量与曝光、抖动、切镜重置，以及连续帧动态物体的历史对应。已完成的开关图不充当独立 SR 画质或速度结论。帧生成未测。[NVIDIA 样例](https://github.com/nvpro-samples/vk_gaussian_splatting) · [NVIDIA DLSS SDK](https://github.com/NVIDIA/DLSS)

## 补色地图的 DLSS 实测

**光线重建开关已在补色后的自建地图上跑通。** 同一 Vulkan 进程、同一混合渲染管线、同一 SPZ、同一个 2.000 秒插值侧视机位，关闭和打开 RR 均得到可见画面。两图输出均为 1280×720；启用后导出的颜色、反照率、深度、法线和运动矢量缓冲均为 853×480。日志记录 `DLSS_ENABLED = 1` 和图像写出。首次切换未触发管线重建，开启后主图全黑；按样例加入 `--updateData` 后解决。仅设置开关和载入 DLL 均不足以单独说明画面成功。

本机私有目录 `rr-color-final` 保存完整 compare.cfg、renderer.log、off_main.png、on_main.png、on_dlss_*.png 以及 RR-compare.jpg。两张最终图 RGB8 平均绝对差为 0.498/255。该数描述两个输出之差，不能代表准确率。该机位的近处缺面在两侧均可见。此次静态暂停曝光没有车辆运动历史，无法判断车尾拖影、标线闪烁、交互延迟或性能收益。GPU 总帧时间 P50/P95、建图显存峰值未测。首次多进程分档探测在 70 秒启动限时中断；本节数据来自随后成功的单进程对照。

```powershell
$exe = (Get-ChildItem "$W/vk" -Recurse -Filter vk_gaussian_splatting.exe | Select-Object -First 1).FullName
& $P -B "$W/E/bind.py" "$W/site/color-locked" "$W/native-color-new" --stage untrained
& $P -B "$F/kitti0009_rr.py" "$W/rr-new" $exe "$W/native-color-new/handoff-side.vkgs"
```

[场景与查看器截图哈希](artifacts.json) · [开关图、引导缓冲哈希与实际尺寸](rr-color.json)

**独立 SR 已实现接入补丁，尚未编译验证。** F 的实验补丁用于 NVIDIA 样例 `d9253468591e03ede90ee519d81d500f444362ef` 的单独源码副本，原发布程序继续提供 RR。补丁改变 NGX 功能发现、最优输入尺寸、创建和评估入口，选择 SuperSampling MaxQuality、自动曝光、原版 NDC 深度和低分辨率运动矢量，传入抖动与历史重置，并在 SDK 创建和首次评估成功时打印证据。补丁已在干净源码上通过 `git apply --check` 并实际应用至私有副本。私有 CMake 4.5.1 + Ninja 的配置阶段返回 `No CMAKE_C_COMPILER could be found` 和 `No CMAKE_CXX_COMPILER could be found`。当前未生成 SR 可执行文件。还需在兼容 Windows C++/Vulkan 构建环境编译并验证同图运行、透明高斯动态运动矢量及 GPU 时间戳。上游的发布版不是应用补丁后的二进制。[SR 接入补丁](../../../cfsd/neural-graphics/vk-dlss-sr-quality.patch)
