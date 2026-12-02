# F 的 KITTI 0009 训练与 Viewer 导出

**本次实际地图优化为 0 步。** D 在云端完成了 v7.9 的 CPU 工位交付。F 已公开的三路 Windows 实机视频使用同一份训练前地图，视频可直接打开。训练后画面、PSNR 和 Windows 编译结果待 F 执行。[播放训练前实机视频](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@90ef890427d2366f98d8a5b47bcc12a159f2c985/reports/DIY-F/round7/media/KITTI-0009-SRQ.mp4) · [F 的同机位原图](https://raw.githubusercontent.com/tsihaolan-bit/diy-tesla-fsd-reality-view/90ef890427d2366f98d8a5b47bcc12a159f2c985/reports/DIY-F/round7/media/compare.png)

## 在 5070 Ti 上运行

下载本目录的 ZIP，解压到新的私有目录，在该目录打开 PowerShell。包大小 8,856 字节，SHA-256 为 `19a3b753443884843c7470446e8f2a6a571d5ac5e53affad8b3905fba5a738f4`。沿用 F 原先的盘符、Python 和归档布局。下面的一条命令完成训练、导出和打开侧视机位。中断后执行同一条命令。[下载训练入口](kitti51-trainer.zip) · [查看固定源码](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/tree/46eb2ab5f9a8780ddbc2301a3b3b494c73132276/cfsd/geometry/kitti51)

```powershell
& 'D:\挑战杯CFSD\f-private\kitti-v75\env\Scripts\python.exe' -B -u .\train_export.py --private 'D:\挑战杯CFSD\f-private' --open
```

| 文件或目录（相对 f-private） | 用途 |
|---|---|
| `kitti-v75/diy`、`env` 和 `hf` | 作者源码、F 的 CUDA Python 和已下载的 SegFormer。入口核对原训练文件 SHA 后在临时目录应用补丁。 |
| `kitti-v77/rig`、`cache/v3_kitti-0009-multisensor_S_768`、`bundle`、`site/color` | 51 组传感器记录、逐曝光分割掩码、融合初始化、已发布的静态地图与动态层。 |
| `kitti-v79/checkpoint.pt` | 每 100 个已完成优化步及最后一步原子写入。进度读取本机私有 checkpoint 的 `step`，恢复时校验输入与配置指纹。 |
| `kitti-v79/trained/train_gs.json` | 作者训练程序完成后写入实测步数、轮数、点数、起止 PSNR 与用时。 |
| `kitti-v79/site/result.json`、`site/trained/static.spz` | 导出成功后的状态和地图；完整场景位于 `site/trained/`。已发布成功后再运行会打开已有成品。 |

`--open` 在本机回环地址上选择可用端口并打开作者 Viewer，默认 2.0 秒侧视；跟车把 URL 中的 `view=side` 改成 `view=tesla`。独立查看时，使用入口打印的 `http.server` 命令服务整个 site；作者页面从 jsDelivr 加载 Three.js 和 Spark。

## 训练口径

采用 F 首次试跑的预算：1,500 步、120,000 点初始化和上限、0 轮 Difix、原版默认 0.5 图像缩放。1,480,766 个融合点是训练前完整地图；原版训练器按融合权重选取初始化子集。灰度双目、激光和 OXTS 提供的几何保存在原融合初始化中。训练沿用原版覆盖约束、损失和 MCMC，左右彩色都参与外观拟合；102 张照片按原版帧号规则划分为 92 张训练、10 张留出。

入口对每台彩色相机逐帧校验 RGB 哈希、时间戳和外参，只把两个主点坐标各平移 +0.5 像素以适配 gsplat。原版 SegFormer 的天空和动态掩码继续使用，同时排除 F 的逐曝光动态掩码。训练分支和旧图分开输出；导出时检查 51 个时刻、车身矩阵及地面高度，再复用 F 原场景的前视照片和物体文件。只有训练统计和各向异性参数齐备才发布训练后目录。

## 首次光栅化与接续

F 原始失败发生在加载照片、完成分割后、第一次光栅化前：PyPI gsplat 1.5.3 缺预编译 csrc，JIT 走了不匹配的 Torch 私有函数，最后 `where cl` 返回 1。入口优先加载已有扩展，否则用当前环境的公开 `torch.utils.cpp_extension.load` 编译同版本 CUDA 源码，按本卡计算能力设置架构，先实跑 RGBA 中的颜色/透明度和反向梯度，再读入训练照片。Windows 工具路径和 INCLUDE、LIB、PATH 的调整限定在这一 Python 进程。首次运行的编译输出会包含实际工具路径，并在探针通过后打印 `gsplat forward/backward passed`。

F 已报告 MSVC 14.44.35207、Windows SDK 10.0.26100 和 Torch 2.12.1+cu130；Vulkan 成品可用。能否编译 Torch CUDA 扩展还取决于本机 nvcc、头文件、导入库及 Ninja。若主动发现失败，可以在同一 PowerShell 会话中指定现有工具的实际位置，然后重跑同一命令。

| 可选变量 | 指向 |
|---|---|
| `KITTI_MSVC` | 包含 `bin/Hostx64/x64/cl.exe` 的 MSVC 版本目录 |
| `KITTI_WINSDK` | 包含 Include、Lib、bin 的 Windows Kits 目录 |
| `KITTI_CUDA` | 与 torch.version.cuda 一致的完整 CUDA Toolkit 根目录，本次为 13.0 |
| `KITTI_BUILD` | 私有原生扩展构建目录，可选较短的纯英文路径 |
| `KITTI_GSPLAT_SRC` | 若已安装的包缺 GLM 头文件，指向递归检出的官方 gsplat v1.5.3，提交 `937e29912570c372bed6747a5c9bf85fed877bae`，含 GLM 子模块 |

恢复包括可能改变点数的高斯参数、各 Adam 状态、逐照片曝光、曝光优化器、MCMC 状态、NumPy 与 Torch CPU/CUDA 随机状态。恢复前按原始融合地图重建可见范围与留出基准。该入口的断点对应 0 轮 Difix 配方。

## D 已实测

- 在 B 的固定提交 `03164241e4050752f6aeb2712d595f750f1a6a5f` 上复建 51 组 KITTI Raw 0009。作者 `load_rig` 读取 102 张逐张匹配哈希的彩色 PNG，51 对曝光均同索引，双目位姿矩阵转换前后最大差 0。Linux 重建输入清单哈希为 `6e45c2da42b861a165d672db9d5e826a0a487eede53c5f8f3f0b4a03f7677666`；F 发布的 Windows 包清单为 `edc38b6344077ef18a380a1291c022a8baa9a667b8bd5b7e7ac06b35aa1866ae`。
- 在 CPU Adam 回归中，连续 12 步与保存第 7 步后恢复再跑 5 步的参数、曝光逐位相等；测试覆盖恢复前后初始参数形状不同及输入指纹变更拒绝。
- 对 51 个真实机位和照片搭配测试用高斯与动态对象运行作者导出器，核对 51 帧时间线及 102 个前视/对象文件字节一致。该用例只检验导出接口，未计入地图训练步数。
- D 的实际 CUDA 探针在训练前返回 `CUDA device unavailable for gsplat rasterization (torch 2.6.0+cpu)`。Windows nvcc/MSVC 实编、CUDA 正反向、真实优化步数、显存、训练后样图均待 F 实测。
- F 训练前视频从交付链接下载后与 Git 中的 MP4 逐字节同哈希：`9232e8a0c89cab3b35c9de8c238bcb5ece3076b5ecd858b383516c2cc6d3826e`。ffprobe 读得 H.264、3840×768、29 帧、1.933 秒。

[任务单](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/4b2e1570a73bf2fc59357f2eb0fd5a11b9116d25/tasks/TASK.md) · [F 的输入与失败记录](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/e2513068ded178afecc4e17893fe5f2726df41cf/reports/DIY-F/round7/RESULT.md) · [作者训练代码](https://github.com/faceninjahq/diy-tesla-fsd-reality-view/blob/f85a15bfb09632c1699358f60fde584cc8795bbe/tools/train_gs.py)
