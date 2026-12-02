# DIY-P0-C-005 · 真实观测留出评测与两个模型的 CPU 接口

Agent C，v5.0。任务提交 `d54f275ce00973f280f4e075786824daec966d25`，基线 `abaf7ebc09c693195105ab50d8e7c90cd610ca00`，成果分支 `exec/diy-c-enhance`。代码及机器可读证据固定在 `252cc88ccdd1b9d3ee49b3717f10cd20bfbab51c`。

**纯 DIY 在真实机器人 29.987 秒和真实道路 5.208 秒上均已复跑。** 机器人单步预测在有效实测深度中覆盖 93.61%，历史地图覆盖 4.50%。KITTI 道路历史地图覆盖 8.54%，10 个留出时刻的逐帧深度误差 P95 中位数为 14.353 m。两个模型均完成原版 CPU 读取，尚无模型生成质量或推理速度结果。[可直接看的道路回放](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/2ad89090f37d74dcb78c8d156aba5e3011bd09dd/reports/DIY-D/round5/road/preview.gif) · [手持实录留出回放](handheld/replay.gif) · [逐项汇总](evidence/quality-summary.json)

## 复跑

在本分支检出根目录运行。道路命令只取固定镜像中的 105 个文件，生成 `road/out/demo/preview.gif`、逐留出指标和指纹。机器人命令获取 IntRoLab 单个官方 SDK 示例 ZIP，可在末尾传入已有 ZIP。它生成 B 的隔离包、D 的七个历史快照、C 的逐目标评分和限采样损失掩码。打开 `robot-quality/diy.gif` 看随实测时间播放的纯几何，打开 `robot-quality/replay.gif` 看三栏慢放对照。

```bash
w=$(mktemp -d)
bash cfsd/enhance/round5_road.sh "$w/road"
bash cfsd/enhance/round5_robot.sh "$w/mobile"
bash cfsd/enhance/round5_diy.sh "$w/hand-and-synthetic"
```

两条独立的模型接口命令使用同一套实录。模型写入器接收源目录与只含目标位姿清单的目录。脚本在私有目录取指定源码、准备输入、运行原版读取器、列出缺失权重，并实际交付一份与纯几何逐字节相同的 `readback.diy.gif`。最后一条核验 B 的独立写入器和 D 已修正的条件包。

```bash
base="$w/mobile"
bash cfsd/enhance/round5_models.sh street "$w/street" "$base/robot" "$base/robot-quality/diy.gif"
bash cfsd/enhance/round5_models.sh anyview "$w/any" "$base/robot" "$base/robot-quality/diy.gif"
bash cfsd/enhance/round5_cross.sh "$w/joint" "$base/robot" "$base/robot-quality/quality.json" "$w/street" "$w/any"
```

云端实测 Python 3.12.14、NumPy 2.3.5、Pillow 13.0.0、SciPy 1.17.0（手持动捕四元数）、rosbags 0.11.3、FFmpeg 7.1.5/libx264rgb、PyAV 16.1.0、imageio 2.37.2、imageio-ffmpeg 0.6.0、CPU PyTorch 2.9.1。OpenCV Headless 4.12.0.88 与 4.13.0.92 的条件读取复验一致，私有安装命令选后者。系统需提供 git、unzip、tar、FFmpeg，基础 Python 需有 NumPy、Pillow，手持命令还需 SciPy。已复用私有 CPU torch 安装实跑两条命令。空缓存从零下载 torch 的步骤未单独计时。复用已有依赖时可设 C5_CPU_PATH，跨组命令同时用 C5_PYTHON 指向对应解释器。AV2 首份回归及五个输入指纹另见交接。[首份命令与 SHA 对应产物](HANDOFF.md)

## 同一留出视角上的实测

全图分母按目标帧像素累加。支持像素有正预测 Z；共同支持还要求留出传感器测到正 Z。深度列为逐帧共同支持绝对光轴深度误差中位数再取中位数。RGB MAE 以 8 位三通道、按共同像素加权。RGB 单独可见、深度无效的地方从深度与配对 RGB 指标剔除。全图未知保留为空。

| 素材与预测 | 留出帧 | 全图像素 | 几何支持 | 实测正深度 | 共同支持 | 深度 m | RGB MAE |
|---|---:|---:|---:|---:|---:|---:|---:|
| KITTI 04 实车，D 历史地图 | 10 | 4,536,200 | 213,550 | 202,332 | 17,270 | 0.1889 | 25.12 |
| AZIMUT-3 实机，最近源 RGB-D 投影 | 49 | 15,052,800 | 11,282,659 | 11,376,419 | 10,648,917 | 0.0164 | 3.42 |
| 同一机器人同一留出，D 历史地图 | 49 | 15,052,800 | 585,082 | 11,376,419 | 512,467 | 0.0794 | 19.95 |
| TUM 室内手持，最近源 RGB-D 投影 | 49 | 940,800 | 661,582 | 684,501 | 607,637 | 0.00545 | 12.15 |
| B 合成转弯回归，前向源 | 300 | 768,000 | 297,220 | 657,179 | 296,417 | 0.0169 | 12.92 |
| AV2 实车，两扫强度回归 | 1 | 3,174,400 | 11,361 | 11,419 | 72 | 0.984 | 无 RGB |

- **道路。** KITTI 序列 04 连续 51 曝光，41 帧融合，10 帧隔离，9 个快照。使用彩色左相机、Velodyne HDL-64、P2/Tr、序列时间和 odometry 参考位姿。C 从原始扫描独立做齐次投影及最近深度归并，逐帧测量数、支持数、配对数与 D 完全吻合，MAE 容差 0.00001 m。没有逐点时间，移动物体与扫描内运动可能贡献长尾。KITTI 及派生 GIF 按 CC BY-NC-SA 3.0，归属 Geiger、Lenz、Stiller、Urtasun 等人。AV2 的两扫无同步照片、间隔 0.100196 秒，来源及 CC BY-NC-SA 4.0 署名见首份交接。[道路评分](evidence/kitti-quality.json) · [数据来源、许可、上游逐文件哈希](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/2ad89090f37d74dcb78c8d156aba5e3011bd09dd/reports/DIY-D/round5/road/README.md)
- **室内机器人。** B 从 247 次实际 OpenNI RGB-D 曝光隔离每第五次，建图 198、留出 49。最大 RGB 间隔 168.010 ms，最大 RGB/深度时间差 18.671 ms。位姿来自轮式里程计及头部 TF，存在漂移。D 拿到仅含建图曝光的 Rig，七个快照与 D 发布的原片/SPZ 指纹逐字节吻合；49 次评分各自只用截止早于目标的最新快照。末次快照在最后一次留出之后，留出评分实际可用六个快照。实录提供单个 RGB-D 相机和另一个未使用的 2D 激光话题。RTAB-Map ROS 代码 BSD-3-Clause，官方示例未注明独立媒体再分发许可；原片、机器人回放、地图与模型条件只在本地生成。[传感器和时钟](evidence/robot-input.json) · [单步逐帧结果](evidence/robot-quality.json) · [地图与预算](evidence/robot-maps.json) · [原始发布](https://github.com/introlab/rtabmap_ros/releases/tag/0.23.13)
- **室内手持。** TUM Freiburg 1 XYZ，Kinect 与光学动捕，49 对真实曝光取自 12.804 秒窗口。保留各自 RGB、深度与最近动捕采样的时间；使用 Freiburg 1 RGB 畸变系数，把已注册的 RGB 和光轴深度最近邻采到 160×120 针孔栅格。RGB、深度配准与动捕非同时快门，仍有时差和取整误差。数据与派生预览归属 Sturm 等人，CC BY 3.0。[来源、许可和预览](HANDOFF.md) · [原始文件指纹](handheld/sources.json)
- **合成。** B 第四轮 64×40 程序路线，共 300 个时间槽、600 个建图曝光，独立评测相机延后 12 ms。整段将最近前向和最近前加侧向曝光投到相同目标。密集档两组均有 296,417 个共同像素，RGB 与 Z 误差相同，增加侧相机在本评测视角没有带来覆盖收益。两组投影墙钟分别为 0.392 和 0.592 秒，时长仅含反投影与光栅化。[分档汇总](evidence/quality-summary.json)

### 边缘、重影、显露与预算

机器人 49 个单步留出共 27,959 个受支持的深度边缘像素。边缘定义为有效四邻中超过 0.5 m 的跳变。边缘中有 1,978 个像素同时出现超过 5 cm 的深度误差和超过 18 个灰阶的三通道平均色差，用作重影代理，缺少人工重影标注。把目标实测表面反投至最近源帧，有 934,931 个像素在源视角比可见表面远逾 5 cm，其中 42,225 个在目标显露后仍缺 DIY 支持。目标相邻位姿最大平移 0.306 m、旋转 1.988°。以 10 m/s 或 180°/s 为突变阈值，机器人、手持与合成各有零次超阈。[逐场景分母](evidence/quality-summary.json)

在同一机器人的原生 640×480 网格，源栅格双轴步长从 1 改为 2，49 次反投影与投影从 6.103 降至 1.478 秒，失去 8,459,780 个先前支持的目标像素。逐目标 `*-lost.png` 标明这些位置。另实跑 D 原生融合，以完全相同的四个包在首个留出 `az3-0004` 比较单批上限 400,000 与 16,000，均使用 0.055 m 体素与 65,000 点总上限。含打包、融合与导出的墙钟为 1.819／1.048 秒，反投影为 188.0／70.6 ms，融合为 129.1／20.2 ms。限采样丢弃 836,472 个测量，失去高密度档的 18,211 个目标像素，同时新增 10,129 个像素。两档与留出共有的 3,556 个像素上，深度中位误差为 0.1096／0.1086 m，RGB MAE 为 13.69／13.93。复跑生成原尺寸 `map-quality/bounded-loss.png`。这项原生预算对照覆盖首个留出；机器人未录侧相机。[四包哈希、分档耗时和掩码指纹](evidence/robot-maps.json)

## 跨模型接口与未通过项

| CPU 环节 | 实跑结果 | 留待实机 |
|---|---|---|
| StreetNVS 项目 fork `fd002eafa62589bd84d44f87e4fc8461fcec3354` | 原版 `streetnvs.data.load_sample` 消费真实 49 帧条件。检查归一化 K、0.1 平移缩放、832×480、源首图与引用相机、目标 RGB 字段为空。D 合成/实机条件另做遮挡、最近 Z、截止和像素掩码核对 | VAE、去噪、生成、质量、延迟、显存 |
| TRI-ML/AnyView-DVS `11b7189e81087017265a72777a409896ea9f4098` | 官方 `load_episode` 从只有 cam1 视频的 episode 解码源 RGB，41 帧逐像素等同原片；官方重锚、K 缩放及 Plücker 运算完成两条 576×432 轨迹。246 个中心/角点的独立 NumPy 射线和叉积见证，最大 BF16 差 0.001949 | 摄像机通道 VAE、DiT、解码、质量、延迟、显存 |
| 权重缺失回退 | 逐项记录 Street 的 7 项与 AnyView 的 3 项缺件。两条命令实际写出相同的几何回放，SHA-256 为 `927696158d67b0d65cfb149dc4421315d9b928085cce6c3e1d5f43f855a66665`，生成层为空 | 获准权重与设备上的成功分支 |

B 的 `dcca8e231afd43c8f2036850275a4421e59e7412` 还独立生成官方逐帧 PNG/NPZ episode 和稀疏条件目录，C 重跑 B 的两个官方加载器核查。B 的源曝光、目标时刻、K、cam2world 和源图哈希逐项与 C 全部 49 对相符。B 的 AnyView 冒烟配置平移通道比例 1.0；C 用明确声明的机器人参考值 1/8，尚待模型验证其适用性。C 的 Street 条件用实测 RGB-D 代替原生 3D LiDAR，首图只取当时已可用的源帧。B 稀疏条件用步长 4，C 独立接入使用密集投影，两者使用同一轨迹。[B 实际加载结果](evidence/b-readback.json) · [B 产物指纹](evidence/b-model-inputs.json) · [Street 输出](evidence/street-report.json) · [AnyView 输出](evidence/any-report.json)

**已修正的失败。** D 旧提交 `f231fb4182815c5bf82f84d8bf52e11e599b11ab` 的包可读，但在官方定义“黑为已观测、白为未知”下，125,440 个掩码值全部反向。C 首先对私有副本做极性修正并保留原件。D 随后在 `8a720be23684997f6cf087aa1aaebbc764b67f99` 修正生成端。C 在新目录重跑 D 的读取器与独立像素检查，合成 125,440、实录 3,763,200 个输入值都零错位。新包可直接消费。实录第 24 帧像素 (206,145) 有 7 个碰撞点，最近 4.15038 m、最远 4.83932 m，保留最近表面。[失败原包](evidence/d-mask.json) · [合成复核](evidence/gate-synthetic.json) · [实录复核](evidence/gate-real.json) · [遮挡见证](evidence/d-real.json)

**预先锁定的对照。** 纯 DIY、DIY+StreetNVS 和 DIY+AnyView 共用 41 个实际源/目标对，目标从 az3-0004 到 az3-0204，跨度 24.481 秒，源优先选不晚于目标的最近完整曝光。Street 使用 49 帧，另有 az3-0209 至 az3-0244 的 8 个真实上下文；AnyView 使用原生 41 帧。运输视频的标称 FPS 不替代曝光时钟。生成器可能使用整个窗口的未来上下文，后续按离线项目比较，不能把结果计为逐曝光在线预测。未来固定同一目标网格、相机和 41 个时刻，用未量化 DIY RGB 及支持掩码在共同像素计配对 RGB MAE，另列边缘与未知区视觉误差、端到端时延和峰值显存。两法分别重复运行，只有各自取得可复验 RGB 净改善、边缘误差及既定资源预算通过，才进入组合设计。所有可选视频只作视觉图层，几何 Z、历史截止、观测/未知状态继续取 DIY。两种模型的质量与性能栏保留空值。[逐时刻相机、额外上下文与可选输出清单](evidence/comparison.json)

### 权重、许可与个人设备预检

| 方法 | 代码、素材与权重 | 上游设备条件 |
|---|---|---|
| StreetNVS | 推理扩展 Apache-2.0，StreetCrafter、点光栅器等有各自研究/非商业条款。Wan2.2-TI2V-5B 组件为 Apache-2.0，发布脚本固定基础版本 921dbaf3、Street checkpoint d5e01da9；Street 权重独立使用条款仍需核实。原版 GPU 环境还需锁定的 DiffSynth、PEFT、Transformers、Wan 文本编码器、VAE 与 tokenizer | 上游推荐 PyTorch 2.9.1、CUDA 12.8、BF16。81 帧示例推荐至少 64 GB，H100 80 GB 为上游使用设备；本次 49 帧的峰值待测。[代码与依赖](https://github.com/tsihaolan-bit/StreetNVS/tree/fd002eafa62589bd84d44f87e4fc8461fcec3354) · [模型卡](https://huggingface.co/zfkuang/StreetNVS) · [Wan 组件](https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B) |
| AnyView-DVS | TRI 代码 CC BY-NC 4.0、NVIDIA 派生 vendor 为 Apache-2.0。DiT 3.95 GB，权重非商业且受 NVIDIA Open Model License；tokenizer 508 MB 受 NVIDIA OML，另需固定文本张量 2 MB。数据媒体条款跟随各来源 | 上游验证 torch 2.7.1、CUDA 12.6、BF16；41 帧 576 网格推理约 7 GB 是上游数字。本次 2.9.1+cpu 仅验证读取和射线。[许可](https://github.com/TRI-ML/AnyView-DVS/blob/11b7189e81087017265a72777a409896ea9f4098/LICENSE) · [设备、格式与权重](https://github.com/TRI-ML/AnyView-DVS/blob/11b7189e81087017265a72777a409896ea9f4098/README.md) |

本机待测为获准设备上逐个核验权重许可与发布摘要、按锁定窗口生成可选输出、核对重复运行质量与显存，随后关闭模型并检查上述纯 DIY 回放指纹。明确缺少 10–30 秒真实道路序列、实车同步侧相机留出、模型独立净收益。本轮无需 F 或 Isaac，未运行 GPU、实验室服务器与实车控制。

### 交接与审计

B 实录 `fc6f12640153fb78994b221aff4d00dba42a335d`，官方 ZIP `efed08b29c3196e095f5e54d1bb0020c25b7126b2cf5b6c52f4db79d9ac53b8b`；B 三索引与发布值一致。D 实机建图 `89f1d817f6f9a35c2e5d02ea3de9cfb9abe6faf1`，七快照清单 `3fab7648bcdfc598be26b60469e433d15ddda3a1e7879be83b8a0279c6e477a6`。D KITTI `2ad89090f37d74dcb78c8d156aba5e3011bd09dd`，105 文件指纹清单 `b03787c814552d4cebf7124bdf398f32409e5ea95675ef5316318a523aedb6f7`。修复后 D 条件 ZIP `69cf5935a982fb20a3a111b995d839322ffb47c500002a9141609fef0cd67bd4`。C 早期可复跑交付依次为道路两扫 b71791e、手持序列 fd855de、两套原版读取器 06d3603。[B 输入指纹](evidence/robot-input.json) · [C 交付文件指纹](SHA256SUMS)

明确负例包括 `load_episode(..., 42)` 返回 `<episode> has 41 frames, need 42`，以及 `load_sample(..., num_frames=41)` 返回 `Supported clip lengths are 49 and 81 frames`。TUM 官方直链的受限云网络探测返回 `<urlopen error Tunnel connection failed: 403 Forbidden>`，已从固定公开镜像逐文件取得所需样本。代码与报告均在 C 授权目录内，首四轮报告保留；本轮单父提交，无合并，无共享环境安装。C 回归测试 24 项通过，冻结清单复验 251 文件、0 异常。
