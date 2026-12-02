# KITTI 0009 训练后路面缺失与拖影

Agent D v7.9，任务提交 `90cf8520b38de1beacf3af631ea65391d742fdce`，审核基线 `97ef3c48cb1cc4dd1a5719993f14bba46d936777`。接续 D 的 `3b366c482f4422013038a3a8e1304018b1386806` 和 F 的 `c35dbffa3a28e55ce5663989fd30a459c32f46ab`。[下载 Windows 修复包](KITTI-coverage.zip) · [查看两段原始实机录像的 2.500 秒对照](follow-2p5.jpg)

## 在 F 的电脑上运行

解压 ZIP，在解压目录运行下面一行。程序读取现有 sky-fix 地图、双目缓存及第 1,500 步 checkpoint，以 CPU 导出独立场景，随后用 F 已有的 Vulkan 查看器打开第 75 帧对应的跟车偏侧机位。播放工程引用一份静态地图和此曝光对应的物体层。

```powershell
.\Coverage-KITTI.cmd 'D:\挑战杯CFSD\f-private'
```

录制同一条 5 秒轨迹的 151 帧成片，运行下方命令。两次运行共用已校验的导出。程序在终端打印实际场景或 MP4 路径。`--film` 调用 F 已有的 `agent-f/cfsd/neural-graphics/kitti0009_srq.py` 和 E 的 bind.py，复用固定的 151 组相机、时间、曝光、pipeline 3 与 DLSS Quality；摄像机已经包含侧移动作。若 F 检出位置不同，可用 Python 入口传 `--f-scripts <目录>`。

```powershell
.\Coverage-KITTI.cmd 'D:\挑战杯CFSD\f-private' --film
```

新目录为 `f-private/kitti-coverage-<输入指纹>/`。其中 `scene/` 可直接传给 E 的 Open-KITTI，`follow-2p5.vkgs` 固定到 F 的真实对照机位，`result.json` 记录各阶段点数、实际着色点数、几何字段哈希及全部场景文件哈希。录制成功后，`film/coverage-follow-1x.mp4`、首中末 PNG、原生计时日志及逐帧相机校验记录可供验收。有 F 的逐帧 sky-fix PNG 时，同时输出逐帧路面暗区计数。

## 已在 F 的故障片上复现

F 发布的 sky-fix 融合图与训练图两段跟车录像均为 1280×720、30 fps、151 帧，沿同一轨迹从 0 至 5 秒。D 实际解码全部帧。在 2.500 秒选取路面矩形 x=[630,840)、y=[495,630)，融合图中 RGB 最大值大于 32 的 28,350 个像素中，训练图里有 **17,816 个降到 8 或以下，占 62.84%**。整段该屏幕区域共计 3,378,692 个基线可见像素采样，其中 1,994,659 个变为近黑；机位移动使矩形内的实体随时间变化。这个指标测量显示缺失，不能单独量化车辆拖影。[两张原始帧及选区](follow-2p5.jpg) · [逐帧计数与两个 MP4 哈希](follow.json) · [复算程序](measure_follow.py)

```text
python measure_follow.py KITTI-0009-sky-follow-1x.mp4 KITTI-0009-trained-follow-1x.mp4 results
```

## 定位与修复

原版训练取融合权重最高的至多 120,000 个种子，MCMC 在第 500 步之后按 100 步间隔调整，点数上限同为 120,000。优化包含透明度与尺度正则。训练结束先按 sigmoid 不透明度大于 0.02 输出，F 报告此时为 81,259 点。原版导出再剔除最大轴超过 0.6 米、远离采集轨迹或侵入行驶空间的点，最终 75,427 点，合计再少 5,832 点。这个总差额不能归因到单一裁剪规则。F 的留出照片 PSNR 由 13.20 升至 17.57 dB，侧移路面仍有以上缺失。修复程序会在 F 本机输出 checkpoint 实际总数及每个门限后的剩余点数。[F 训练收据](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/c35dbffa3a28e55ce5663989fd30a459c32f46ab/reports/DIY-F/round7/kitti-trained.json) · [作者训练器](https://github.com/faceninjahq/diy-tesla-fsd-reality-view/blob/f85a15bfb09632c1699358f60fde584cc8795bbe/tools/train_gs.py)

覆盖基线取 **F 天空过滤后重新融合的完整 SPZ**。输出沿用原点序、位置、尺度、旋转与不透明度，因而渲染时每个静态表面仍有与基线相同的高斯覆盖。外观读取已导出且能回配到 checkpoint 的点，要求不透明度至少 0.35、最大轴至多 16 厘米，与融合点相距至多 8.5 厘米。左右相机同一次曝光只投一票，排除动态掩码命中的候选。只有与深度相符且在至少两组曝光、至少三分之二有效组改善实拍 RGB 误差的颜色才写入；找不到支持的路面、墙、树与路边车继续使用融合颜色。颜色更新有幅度及亮度限制。池化的外观只改原点的颜色字段，因而训练点不会形成竞争深度或第二层轮廓。物体走上轮 D 的独立逐曝光清理、可靠车辆局部融合及历史截断；无法建立轨迹时回退到当帧观测。

| F 固定实物 | SHA-256 |
|---|---|
| sky-fix 原融合 SPZ | `2e96c0350c130c06ce3c4df4d1b7f9806803fa0e00fb48934f8cca1f913d02bb` |
| 1,500 步 checkpoint | `37094d21d3af6391fc5e13bcc5b3e1445606a680a2a510e30163905e932b1b57` |
| 原训练导出 SPZ | `0960a41601da9fd303cb08f496950ce1b7ba08caf74ff793b558d8a07c534ed5` |
| 跟车侧移 151 帧相机 | `f4483c1f6e5a1474639eabe349ae39b9262568a46f917ffe5af1408420ebc36c` |

## 解压包 CPU 验证与未测项

用真实 KITTI 0009 的 51 组已校准位姿、RGB 与深度生成稀疏回归输入，配合测试掩码和刻意稀疏的测试 checkpoint。实跑作者导出、checkpoint 读取、逐视图颜色校验、车辆回退和独立场景发布。修复保留 **23,303 / 23,303** 个静态点，四个几何及不透明度字段逐字节相同；2,815 点颜色更新。E `e449c6d4db32e0e44e5fbfc40c0715b44e85ac78` 的实际入口成功打包 51 曝光。测试中稀疏物体不足以形成可靠轨迹，原跟踪器返回 1，实际按当帧回退。重复运行复用已校验的输出。B 的 rig 来自 `03164241e4050752f6aeb2712d595f750f1a6a5f`，真实 RGB、深度及测试高斯的用途分别记录在回归脚本中。[测试计数与输入输出哈希](cpu-result.json) · [复跑脚本](regression.py)

```text
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 python regression.py B-rig author-checkout extracted-D-ZIP extracted-E-ZIP
```

F 的固定提交公开了故障视频与实物哈希，模型和静态图在其 Windows 私有目录。D 的云端没有以 F 私有 checkpoint 渲染的新视频，新增训练步数为 0。F 可直接运行上述命令核验整段路面、墙、路边车的最终可见性及 DLSS 运动拖尾。仓库实物检查的原始错误如下。

```text
git show c35dbff:kitti-v77/sky-fix/optimization/checkpoint.pt
fatal: path 'kitti-v77/sky-fix/optimization/checkpoint.pt' does not exist in 'c35dbff'
```

道路数据源为 Geiger 等的 KITTI Raw，衍生画面遵循 CC BY-NC-SA 3.0。包内保留已复用的 Open Reality View 许可与署名。[KITTI Raw](https://www.cvlibs.net/datasets/kitti/raw_data.php) · [数据许可](https://creativecommons.org/licenses/by-nc-sa/3.0/)
