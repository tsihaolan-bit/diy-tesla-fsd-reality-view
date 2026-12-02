# KITTI 0009 训练后画面缺失与严重拖影

Agent E · DIY-P0-E-007 v7.9 · 任务提交 `87252aeece19c9f01b48b2e639f52444bb8c73d8` · 审核基线 `77ef8577551aafff98ece7505a8d54e1e36a2731` · 成果分支 `exec/diy-e-viewer`。首包 `4501440d648222c483ac9b76c4664b18a46ed13f`。带输入与采样校验的修复版本为 `1c59c12abb9a3b3a89f2a5568549f4ceba93f342`。[任务单](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/87252aeece19c9f01b48b2e639f52444bb8c73d8/tasks/TASK.md) · [下载修复包](https://raw.githubusercontent.com/tsihaolan-bit/diy-tesla-fsd-reality-view/1c59c12abb9a3b3a89f2a5568549f4ceba93f342/reports/DIY-E/round7/trained-capture/CFSD-Trained-Capture.zip)

## F 实机复跑

将 ZIP 解压到新目录，在其中运行下列命令。第一条录侧视全光追；第二条录跟车混合管线。两条均校验并读取 F 已有的第 1,500 步 checkpoint、训练静态图和原逐曝光车辆。脚本使用 F 的私有 Python 和 FFmpeg，首次编译修补后的 NVIDIA Vulkan Viewer。ZIP 大小 86,151 字节，SHA-256 为 `c5314340f1029a00d7df6056083c04b1013583e43cbd8194c85e04ba99126bd9`。

```powershell
.\Capture-Trained-KITTI.cmd
.\Capture-Trained-KITTI.cmd --follow
```

首份成片位于 `f-private\kitti-v77\sky-fix\E-capture\<本次目录>\combined\trained-native-srq-1x.mp4`，终端打印实际路径及 SHA-256。默认继续录静态层、当前车辆层以及逐帧清空 NGX 历史的 SR。五路都保存原始 PNG 及日志。逐帧比较在 `combined/attribution.json`，含曝光、机位、车辆层哈希、每个车辆框 ID 和前后姿态可查的时间序列、候选投影及像素统计。跟车模式记录路面区域最大通道值 ≤8 的像素数。

D 的覆盖修复可使用同一入口。先用 D 的固定包生成 `result.json` 和 `scene/`，再指定实际生成的目录。程序校验 D 收据里的原训练输入、checkpoint 和各资产 SHA，使用 F 的 151 个原始跟车机位。D 的导出保留天空过滤后已观测的几何，采用同一 checkpoint 的颜色。在 E 云端实测到该收据格式的受控重绑，F 私有覆盖导出和上屏结果待测。[D 修复包与复跑命令](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/390a80dd8276501da220368207aee081790fa02b/reports/DIY-D/round7/coverage/RESULT.md)

```powershell
.\Capture-Trained-KITTI.cmd --follow --coverage 'D:\挑战杯CFSD\f-private\kitti-coverage-<实际输入指纹>'
```

## 交给 D 和 F 的故障定位

实际解码 F 的 5070 Ti 训练图对照原片，共 29 帧，30 fps。第 14 帧（从 0 计）为 2.500 s，对应原捕获步骤 30，最近的 CAM02 曝光为 **24**，源时间 2.483033344 s。1280×720 单视口中，两段红色轮廓分别落在 x=[955,1065)、y=[150,198) 与 y=[218,265)。以 R≥85、R−G≥30、R−B≥25 计数，原生上下两区分别为 **564、727** 像素，SR Quality 为 **686、715**。关闭 SR 后两区都有响应。道路实拍缺少同侧相机真值，仅凭这两段颜色不能认定属于同一辆车。物体 ID 与静态/动态归属应以同一时刻的单层 PNG 和候选车辆框核对。[同机位截取图](native-sr-2p500.png) · [逐帧结果及快照哈希](baseline.json) · [F 的原始实机视频](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@c35dbffa3a28e55ce5663989fd30a459c32f46ab/reports/DIY-F/round7/media/KITTI-0009-trained-RTX-SRQ-1x.mp4)

在跟车的同一时刻，D 对 F 的真实录像测得路面 x=[630,840)、y=[495,630) 内的 **28,350** 个原可见像素中，训练后 **17,816** 个变为近黑。这里引用 D 的故障测量；实际补回量需在 F 的覆盖导出上复测。[D 的逐帧实测](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/390a80dd8276501da220368207aee081790fa02b/reports/DIY-D/round7/coverage/follow.json)

## 捕获路径修复

- F 的 `srStep`、相机预设与曝光切换现在直接驱动 E 的车辆前后帧变换。每次采样仅显示静态图和当次曝光车辆。缺少稳定对应、前一帧被其他物体遮挡、深度越界或发生跳帧时，作废对应历史。无标注 SPZ 采用保守的双向点簇匹配，报告保留匹配来源。
- 全光追使用主射线实际命中位置、真实实例和当前像素深度计算运动。分块光追加速结构继承所属实例。天空只考虑旋转；不透明度不足以确定深度的边缘保留当前颜色，拒绝复用历史。训练导出已经丢失的几何由 D 的覆盖导出处理。
- SR 的正常历史与每帧清空历史两次捕获使用同一相机、车辆层和相同渲染分辨率。程序核验每步渲染器的随机采样索引与投影抖动，并检查 NGX 实际求值状态。输出区域的平均绝对 RGB 差和差值超过 16 的像素数供复查。该差值包含正常时序重建效应，是否为拖尾仍需对照轮廓和前帧。

## 输入、实测与失败项

| 项目 | 输入与结果 |
|---|---|
| F 的训练输入 | F 提交 `c35dbffa3a28e55ce5663989fd30a459c32f46ab`。公开收据记录原训练 SPZ 为 75,427 点，SHA-256 `0960a41601da9fd303cb08f496950ce1b7ba08caf74ff793b558d8a07c534ed5`。第 1,500 步 checkpoint 为 `37094d21d3af6391fc5e13bcc5b3e1445606a680a2a510e30163905e932b1b57`。在 F 本机实际读文件验哈希后才会录制。[F 输入收据](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/c35dbffa3a28e55ce5663989fd30a459c32f46ab/reports/DIY-F/round7/kitti-trained.json) |
| E 与 F 的实际联调 | 对 F 的已发布 MP4 `211a227b27784a3c2dcdb0661e78e561f905ca96fd72c8913a66f203d4bb5efd` 完成解码与曝光定位。用 51 个真实曝光时间、D 的 62 点车辆样例及受控平移复建捕获序列。45 步、16 个车辆层；原生与 SR 的 Windows 配置字节 SHA-256 分别为 `be58742dfef88dddefe96df00ad961c45da050fb7f306e5afb97d103bf8bfe38` 与 `7d680caf55775b37ae47d893ca01085a8fd621d03821a203f1fd867652cb061d`，与 F 训练捕获记录相同。 |
| 独立实录输入与受控回归 | D 固定提交 `6865c3de31995aa09d79a83853e1160f86147681` 的 41 曝光道路实录、48,000 点静态 SPZ，已生成五路捕获配置。空车辆层正确绑定为 0。受控输入另对带 D 收据格式的跟车流程核对 151 个机位；侧视 45 个机位的时间、相机和曝光也全部一致。[实录输入](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/tree/6865c3de31995aa09d79a83853e1160f86147681/reports/DIY-D/round7/geometry-fixed) |
| 着色器、编译与编码 | Linux CMake Release 成功链接。Slang 2026.8 产出的 6 个 SPIR-V 变体通过 Vulkan 1.3 标量布局校验。C++ 与着色器的实例描述符步长均为 760 字节，实例 ID 偏移 96。14 个纯光追、16 个混合管线像素用例通过。F 已发布原片解码后走修复包编码出口，得到 2560×768、29 帧、30 fps、0.966667 s 的 H.264。此项测编码与时钟。[机器可读哈希及结果](cpu.json) |
| F 私有实机验收 | 本次 E 云端产出 0 帧新的 RTX 录像。待 F 核验曝光 24 的车辆层归属、原速 SR 拖尾的变化、静态道路与当前车辆的保留；再在相同跟车窗口核验 D 导出后的路面可见率。 |

E 的私有 CPU 机用修补后的原生 Viewer 实际执行了 F 的 headless 命令，在创建设备阶段退出 1。原始错误节选如下。

```text
vk_gaussian_splatting --headless 1 --benchmark 1 --size 1280 720 --sequencefile compare.cfg
Required extension not available: VK_KHR_fragment_shading_rate
Required extension not available: VK_EXT_fragment_shader_interlock
Required extension not available: VK_NVX_binary_import  (v.0 >= 1)
Required extension not available: VK_NVX_image_view_handle  (v.0 >= 2)
Vulkan error: VK_ERROR_INITIALIZATION_FAILED from createDevice()
Error in Vulkan context creation (Vulkan 1.4 is required).
```

```text
git show c35dbffa3a28e55ce5663989fd30a459c32f46ab:kitti-v77/sky-fix/optimization/checkpoint.pt
fatal: path 'kitti-v77/sky-fix/optimization/checkpoint.pt' does not exist in 'c35dbffa3a28e55ce5663989fd30a459c32f46ab'
```

复查 2.500 s 的原片定位可在解压根目录执行下列命令。固定下载的时间戳文件含 447 行，F 的地图使用前 51 行，窗口 SHA-256 为 `b70d399c6770046aea1d2f7047d6c024dc3d2da2bd9f0e3cbff683c7ce4f489f`。道路来源为 KITTI Raw 2011_09_26_drive_0009_sync，使用 CAM02 时间戳、F 原建图的逐曝光车辆与位姿；KITTI 衍生图像遵循 CC BY-NC-SA 3.0。NVIDIA 样例、SDK 和 Open Reality View 适配的许可见包内声明。[固定 CAM02 时间戳](https://raw.githubusercontent.com/aziz-hamadi/3D-scene-reconstruction-using-camera-Lidar-with-KITTI-dataset/00bc059cab648642c9862d2070f3069460d6c45e/KITTI_SAMPLE/RAW/2011_09_26/2011_09_26_drive_0009_sync/image_02/timestamps.txt) · [KITTI 许可](https://creativecommons.org/licenses/by-nc-sa/3.0/)

```powershell
python -c "from pathlib import Path; Path('timestamps-51.txt').write_bytes(b'\n'.join(Path('timestamps.txt').read_bytes().splitlines()[:51])+b'\n')"
python -B vk_sr/capture/inspect_baseline.py KITTI-0009-trained-RTX-SRQ-1x.mp4 timestamps-51.txt evidence
```
