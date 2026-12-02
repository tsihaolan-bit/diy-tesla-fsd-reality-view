**[播放修复后 KITTI 0009 原速成片](open-reality-view/road/kitti0009.mp4) · [同一镜头并排，左为上轮、右为本轮](open-reality-view/road/comparison.mp4)**

1.05 秒附近，双目和激光实测支撑的路面已经从车道中央接近两辆远车，右车的悬空感减轻，左车外侧及两车后方仍有空洞。两版保留相同车辆轨迹、相机和 51 个曝光时刻；在上游分层输出的左右车底邻域，实测拼接分别补上约 64/177、199/266 个原空洞采样，车身位置未移动。

本次使用上游 `GroundMosaic`。逐帧从本次 Velodyne 扫描拟合行驶车道的坡度，将两路相机的真实颜色与已配准的实测双目/雷达深度投进 12.5 cm 网格，只在原渲染透明度低且周边两格内有路面支持时采样。每个网格可以沿用当前曝光之前的实测样本。KITTI 缓存与上轮相同，原版 Light 的其它设置沿用；车辆仍为可见表面估计，近路面的路缘与车底可能进入高度容差。云 CPU 3 线程建图、渲染及编码共 **629.059 秒**，视频时长 **5.279 秒**。[运行及局部支持记录](open-reality-view/road/metrics.json)

从成果分支根目录复跑使用上轮的私有环境与轨迹。视频遵循下文 KITTI 署名及 CC BY-NC-SA 3.0 许可。

```bash
RV_CPU_THREADS=3 RV_MIN_FREE_GB=4 bash cfsd/enhance/open_reality_view/replay.sh \
  /tmp/orv-0009 /tmp/orv-0009/measured-road.mp4 \
  reports/DIY-C/round7/open-reality-view/tracked/observations.json --measured-road
```

---

**[播放 KITTI 0009 同机位对照 · 左为原片，右为接入车辆轨迹](open-reality-view/tracked/comparison.mp4)**

原版 Open Reality View Light 的同一段跟车镜头从正后方移到 18° 侧后方。两侧各 960×540，共 51 次真实曝光，全部显示时间戳和最后一帧时长一致，原速 5.279 秒。左侧取自上一轮交付 `010c61e`，右侧由本次在云端 Xeon Platinum 8573C 上重建。改善集中在车辆。第 10 帧，原片远处空白的位置出现了两处车身轮廓，但其下方路面仍有空洞，车辆显得悬空；第 40 帧，道路左侧远车的轮廓也更完整。树冠、墙面和侧后方噪点仍明显。按原生画面对齐统计，RGB 任一通道相差超过 25/255 的像素平均占 0.71%；这衡量变化范围，无法量化拖影减少的幅度。

| 轨迹来源及代价 | 本次实跑 |
|---|---|
| 车辆身份 | 在 KITTI 前左彩色相机 CAM02 的原始图上运行 COCO 预训练 YOLO11n-seg 和 ByteTrack。最终有 15 个跟踪 ID，断开后重新观测得到 24 段。编号可能分裂。 |
| 三维位置 | 在车辆轮廓内取对应的已标定灰度双目与 Velodyne 深度，投到 OXTS 世界坐标。以首次实测表面的中心和尺度初始化；通过连续曝光内的双向光流与相机位姿验证静止投影，可信运动才更新位置。每次有效观测含 7–73 对匹配特征。遮挡、边界或深度不一致时中断。 |
| 留下的观测 | 117 个，覆盖 48/51 帧；115 个符合静止投影，2 个有位移证据。第 0、42、43 帧保持未知。编号、位置和尺寸均为传感器估计；尺寸只覆盖可见表面。官方 Tracklet 压缩包的云端下载返回 403，已有 D/F 云端结果未提供这 51 帧逐车完整的可用三维轨迹。 |
| 运行时间 | 云 CPU 车辆分割、关联和三维特征验证约 92 秒。使用缓存轨迹的 Light 建图、渲染和编码共 **675.815 秒**，2 个计算线程，与另一项云端渲染同时运行。旧片的 512.148 秒为另一轮 3 线程测量。 |
| 原版对象层 | 旧片末帧静态 328,616、动态 0 个 Gaussian；本片末帧静态 327,299、动态 4,925。此为原版汇总的图层计数。 |

两侧使用 KITTI Raw `2011_09_26_drive_0009_sync` 同一固定镜像、B 的 `0316424` 适配器、同一上游 `cc9fc1d` 与 Light 配置。场景输入仍使用两路彩色相机、灰度双目、激光雷达和 OXTS。51 张 CAM03 原图逐张匹配 B 公布的哈希，两路由双目补充的有效深度像素总量也与旧片一致（11,929,848、11,500,848）。重新生成的输入包总索引以 `6e45c2da` 开头，旧片为 `19555731`，两份缓存未做逐字节等价推断。完整运行指标和带原始曝光时间的轨迹可直接下载。[运行指标](open-reality-view/tracked/metrics.json) · [可直接复用的车辆轨迹](open-reality-view/tracked/observations.json) · [固定素材](https://github.com/aziz-hamadi/3D-scene-reconstruction-using-camera-Lidar-with-KITTI-dataset/tree/00bc059cab648642c9862d2070f3069460d6c45e/KITTI_SAMPLE/RAW/2011_09_26)

已有上一轮 CPU 环境时，从本分支根目录运行下列命令即可重建右侧；脚本默认支持原先的无轨迹调用。此云端小内存实例将上游保留可用内存的门限设为 4 GiB。

```bash
RV_CPU_THREADS=2 RV_MIN_FREE_GB=4 bash cfsd/enhance/open_reality_view/replay.sh \
  /tmp/orv-0009 /tmp/orv-0009/with-tracks.mp4 \
  reports/DIY-C/round7/open-reality-view/tracked/observations.json
```

需从传感器重新估计轨迹时，在私有环境中使用 CPU PyTorch 2.9.1、torchvision 0.24.1、`ultralytics==8.3.249` 和 `lap`，将已准备的 KITTI 缓存与官方 `yolo11n-seg.pt` 传给 `python cfsd/enhance/open_reality_view/measure_tracks.py CACHE WEIGHTS OUT.json`。本次权重 SHA-256 为 `55ed65c56c91713d23e8402371c6c49a6fd84f257f7dce452e8d70e41dcbe152`，遵循 Ultralytics AGPL-3.0 授权。视频与轨迹由 KITTI 数据制作，采用 CC BY-NC-SA 3.0，原作署名及 Open Reality View 许可见下文。[跟踪权重](https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n-seg.pt) · [Ultralytics 许可](https://github.com/ultralytics/ultralytics/blob/v8.3.249/LICENSE)

---

# Agent C · KITTI Raw 0009 跟车成片

**[下载 MP4 · 960×540](open-reality-view/kitti0009.mp4)**。私有云 CPU 实际生成 **512.148 秒**，含 Small 深度模型加载、51 组观测建图、渲染和 H.264 编码封装。输入缓存准备、依赖安装和权重下载单独进行。首末次观测相隔 5.175706411 秒，视频含末帧显示共 5.279 秒。从正后方平滑移到 18° 侧后方，单镜头原速。逐帧解码得到 51 张不同画面，最大显示时间戳误差 462 ns。

- 任务为 `taskC@3a581175b0844122239f1818150e0783693a15ad`，审核基线为 `44acab85635c0da78707476ea033e10ffefb8a13`。原版 `scripts/run_live.py` 读取未改动的 `configs/reality_view_av2_light.yaml`。配置 SHA-256 为 `44931482b54c31feb9a246dca531920dc2bc307506905f82a27bf27e7afe4f9f`。设备为 Intel Xeon Platinum 8573C，PyTorch 2.9.1+cpu，3 个计算线程，修复模型关闭。[原版配置](https://github.com/niconielsen32/open-reality-view/blob/cc9fc1d8308c6a20b905f36d86b42f77a170573f/configs/reality_view_av2_light.yaml)
- B 的多传感器输入索引 SHA-256 为 `19555731159bc1bfe646b410f1bb9a021361cf759c8fd9bdcce5a6c0b5a0b7a0`。使用两路彩色原图、灰度双目实测深度、51 扫 Velodyne、各自的标定及 OXTS 位姿。每组在最后一个传感器时间戳到达时交给回放器。左、右颜色相机分别有 11,929,848 和 11,500,848 个由双目补充的深度像素。以 4 像素网格接入已配准深度，保留原始雷达点。片中路侧车辆来自观测，本次未使用车辆轨迹。KITTI 前视相机覆盖有限，起步建图和侧后视野有可见空洞。[B 组固定适配器](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/03164241e4050752f6aeb2712d595f750f1a6a5f/cfsd/sensors/kitti_multisensor.py)
- 原版流式 Gaussian 建图、CPU 光栅器和时间稳定处理输出原生尺寸主画面。封装在上游仪表盘缩放前取帧，按实际组时间戳写入 H.264。原版 light 使用的 Depth Anything V2 Small 权重在本地转换后，与 HF 发布的 safetensors 字节一致，SHA-256 为 `3152477ce0d8d6978d76b995120de97cb5b928701fd0f817769f59e249a16b70`。成片 SHA-256 为 `d69171337a2f6388d1442bfcc9e7cd2ab285c0b58899d49236eb8b1a441c6ea4`。[官方权重指纹](https://huggingface.co/depth-anything/Depth-Anything-V2-Small-hf/blob/main/model.safetensors) · [本次运行指标](open-reality-view/metrics.json)

在 C 成果分支检出根目录执行。脚本获取固定版本的上游、B 适配器和权重，已有同一份 B 缓存可用 `KITTI_CACHE` 指定。使用 Linux、Git、Python 3.12、CPU PyTorch 2.9.1、transformers 4.57.6、safetensors 0.8.0、OpenCV 5.1.0.95、NumPy 2.5.5、SciPy、pandas、Pillow、PyYAML 和 PyAV（实跑 19.0.2）。

```bash
bash cfsd/enhance/open_reality_view/replay.sh /tmp/orv-0009 /tmp/orv-0009/kitti0009.mp4
```

KITTI Raw 数据和本片遵循 CC BY-NC-SA 3.0，署名 Andreas Geiger、Philip Lenz、Christoph Stiller、Raquel Urtasun 与 KITTI Vision Benchmark Suite。本片为 KITTI 观测的跟车视角重建。Open Reality View 使用 PolyForm Noncommercial 1.0.0，深度模型 Small 使用 Apache-2.0。[KITTI](https://www.cvlibs.net/datasets/kitti/) · [数据许可](https://creativecommons.org/licenses/by-nc-sa/3.0/) · [上游许可](https://github.com/niconielsen32/open-reality-view/blob/cc9fc1d8308c6a20b905f36d86b42f77a170573f/LICENSE)

Required Notice: Copyright (c) 2026 Nicolai Nielsen (https://github.com/niconielsen32). Commercial use requires a separate licence from the copyright holder; open an issue on the repository to ask.

---

# Agent C · DIY-P0-C-007 v7.1

KITTI 04 云端代理样例中，沿车道重复的车尾已写入单份静态 SPZ。用 D 的正式修复重建、再用 E 的 Viewer 同机位读回后，末帧独立旧车位的侧视投影面积从 **193 降到 2 像素**，当前车辆的 **326/326 个实测表面回波**保留；在独立留出的 1,931 个共同有效像素上，深度 MAE 由 **0.505 降到 0.381 m**。[末帧同机位前后画面](side/kitti04/single-2.png) · [快照及车辆图层 SHA-256](SIDE.md) · [米制结果](evidence/04-quality.json)

| 道路检查 | 实测结果 |
|---|---|
| 首、中、末的单份 SPZ、连续切换、历史回看及恢复实时 | 同一世界侧视、960×420、同一曝光与截止。原版每次一份可见静态层；分层后每次一份可见静态和一份当前物体层。切换的像素差另列，包含未通过轮次。 |
| 帧 25 与 50 的旧车位 | 可见点中心面积 159→3、193→2 像素。独立留出车位内几何点为 1,950→6、2,658→6。 |
| 当前车、路面、围墙 | 三次当前车分别保留 287/287、294/294、326/326 个实测回波。末帧留出标线的 101 个深度配对均保留，MAE 0.164→0.088 m。围墙从 8 到 9 个配对，MAE 0.0352→0.0359 m。 |
| KITTI Raw 0009 停车对照 | 帧 40 的停车框中，48k 和 120k 两档的深度变化均为 0 像素。固定档 9 个留出时刻的全支持深度 MAE 2.7971→2.8038 m，此项轻微退化。 |
| 时间与录像 | 两段各 41 份建图原片与扫描均无重复，KITTI 04 的 9 个回放帧均有不同 RGBA 哈希。 |

[首帧对照](side/kitti04/single-0.png) · [中帧对照](side/kitti04/single-1.png) · [末帧源曝光与 ROI](side/kitti04/s00040-source.jpg) · [Raw 0009 末帧](side/kitti0009/single-2.png) · [0009 前后深度及覆盖](evidence/09-quality.json)

## 单载、切换和录像归因

在 E bbdc45e3f3aa69bb1c9b721215f4af021bae5dbd 上，04 原版和正式分层版各有 9 张读回。分别与同一文件、机位和时刻的新页面相比，连续切换、历史、重复选择与恢复实时的 RGB 差异均为 **0/403,200 像素**。原始静态层中就有旧车位；在这组对照中，没有观测到重复挂载。修复前后同一机位的变化分别为 122、3,513、3,945 像素；只关闭当前车辆层时，分别有 157、73、114 像素的颜色变化超过 2/255。[逐图像素及前后 SHA-256](side/kitti04/pixels.json) · [原始渲染节点](side/kitti04/before-audit.json) · [分层渲染节点与矩阵](side/kitti04/after-audit.json)

严格逐像素复现仍有波动。在另一轮 E f0cd987 的 04 原版读回中，首张切入与单载相差 5,700 像素，中、末和恢复末帧均为 0；节点数保持正确。D 的另一轮修复末帧首次切入相差 5,903 像素、恢复后为 0。0009 的首轮 C 读回中，同一地图的各加载路径均为 0 差异；但原版和修复两次独立启动的首帧，静态几何字节相同、车辆层为空，帧缓冲仍相差 2,375 个像素。单帧颜色变化本身不能定量为重影。本次证实的主因来自实测几何，首次绘制差异的成因尚未确定。[早期 C 单载与切换读回](evidence/early-view-diff.json) · [D 的切换差异与画面](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/fe2ed94e129497a0bca445f1fb86dced91586782/reports/DIY-D/round7/RESULT.md) · [0009 逐图差异](side/kitti0009/pixels.json)

**从空输出目录的一键复验已跑完，退出码 0。** 两段道路分别对原版和修复版各读回 9 张，共 36 张。04 的几何评测 JSON 与上轮字节一致，末帧车辆开关仍为 114 像素；首帧开关超过 2/255 的像素由 157 变为 2,157，首帧画面不宜作为精确车辆面积。04 每种地图内部的单载/切换/恢复仍无差异。**0009 的逐像素回归未通过**：修复末帧在连续切入、历史恢复时均与单载相差 1,707/403,200 像素。同一原片、相机矩阵、静态 SPZ、62 点当前车辆层均核对一致，始终是一份静态加一份当前图层。此处是同地图的读回差异，不计入旧车位几何量。验收命令的退出码表示流程与身份校验通过。[全部 36 张的哈希和差值](evidence/fresh-replay.json) · [单载末帧](side/kitti0009/repeat-single-last.png) · [连续切入末帧](side/kitti0009/repeat-switch-last.png)

## 复跑与交接

在 C 成果分支根目录，传入私有的 Three 0.180.0 / Spark 2.4.0 node_modules。其他依赖为 Python NumPy、SciPy、Pillow、Node/Playwright 与 Chromium。工作目录须为新路径。末尾可加两个已有缓存目录，详见侧视说明。

```bash
bash cfsd/enhance/round7_ghost_replay.sh /tmp/c7-side "$NODE_MODULES"
```

产物在 /tmp/c7-side/layers/、pixels04/、pixels09/ 及 before04/、after04/ 等原始读回目录。快照发布方、数据源、许可、各图层全哈希、误差分母和独立复跑命令见 [侧视说明](SIDE.md)。B 的 CAM03 只到评测端，训练/模型输入只用观测源和位姿。实际跨组依赖如下。

| 工位 | 只读固定提交 | C 实际使用 |
|---|---|---|
| B | 51d306c9edbbcd811ca4d123d21ba2d20f81d299；68b23f033cb7a7f611b20634dc1c7fb1477e5c50 | 0009 的 observed 索引 d6c0684354e2ee4b7bb3bb1a64e1a870dec5383997e394a2f90d52758d49cfba、CAM03 评测索引 985a6ec3428ff6b6fbda8458833e895a2de43000f940df14b13e7b1f9379211d；双路段同步见证输出与发布方字节一致。 |
| D | 6713726fbb082ab544e92b2d177e1016c53b369d；9a07e49876101cbbf52f2f5ef5182085baa70940；e42156fbdf9e6289bc2487bb76687cdf4531e3c4 | 重建 04 原版及分层版，105 个源文件的索引 b03787c814552d4cebf7124bdf398f32409e5ea95675ef5316318a523aedb6f7。分层版首中末静态、物体、原片和时间线逐字节通过 D 发布包校验。0009 两档的首中末静态及当前物体 SHA 均匹配。 |
| E | f0cd987f984ea52f0b6042cdc6881da372c08243；bbdc45e3f3aa69bb1c9b721215f4af021bae5dbd | Chromium/SwiftShader 实际读回相同世界机位上的 framebuffer，记录收到的 SPZ、当前源图 ID、挂载 UUID 和投影矩阵。 |
| G | C 首次输入 3a19fa92acd12dbf584ec8e43d0ffe98d0d92e94；双模型交接 e94f0cc5f4fe2718c94c4ae5f7a692888ca40ee7 | 准备、官方模型读取、权重缺失时的 DIY 回退和独立 RGB 导出入口已实测。尚无 G 硬件输出供同视角质量计分。 |

## v7.0 的 CAM03 和 30 秒基线

AnyView 9 帧、StreetNVS 49 帧的默认窗口全部采用实拍标定/位姿，其中 9 个时间留出可直接互比。CPU 核对目标图未入条件、射线、原生/模型尺寸、未知区域掩码和 fallback 哈希。纯几何的两档相机留出覆盖为 9.470% 和 20.811%；限于 15,394 个共同有效像素，48k/120k MAE 为 2.848/2.733 m。模型生成质量、运行耗时和显存待实际权重推理。[G 的可运行命令](HANDOFF.md) · [比较方法、ROI、闪烁、最差例及资源](MODELS.md)

30 秒 AZIMUT-3 室内实录独立复跑，单向延迟 0/2,000 ms 两次都是 198/198 包，丢失与重复均为 0。末帧原片为 az3-0246，两次都读到 8,979 个几何变化像素。末帧地图就绪分别为 30.452/32.216 s，实际绘制末帧分别为 37.787/40.685 s。末帧静态 SPZ、画面 RGBA 在两次运行间分别一致。这是室内实时链路；道路侧视数据及 5.155 s 共有窗另列。[0 ms 链路日志](evidence/live-0.json) · [2,000 ms 链路日志](evidence/live-2000.json)

## 未通过项与个人机复验

- 中段留出围墙框缺共同测距；第 29 帧前车框修复后仍有 6.46 m 深度误差。虚拟侧面没有同步实拍侧相机。本报告度量旧位置占用和当前实测表面，隐藏车身的几何完整度未知。
- G 的原截图尚缺源片段、原曝光、静态及当前物体 SPZ 哈希、世界/投影矩阵、画布、Viewer 模式和视频帧 PTS。待这些信息齐全后，在个人机用相同参数分别单载、连续切换和历史→实时，回传三张原分辨率画面、图层与时间记录。云端数字适用于两段固定 KITTI 样例。
- 早期运行 `node .../side_ghost.cjs --url http://127.0.0.1:8963 --lock reports/DIY-C/round7/ghost-lock.json --out /tmp/cfsd-c7/e71-before` 在恢复实时的读回报 `page.evaluate: Error: Side-view sort did not settle`。C 的初版检查把动态槽数当作有效点数，报 `2048 !== 365`，已修正为检查有效透明度和物体 SPZ 的真实点数。早期临时场景使用外部符号链接，E 报 `Asset symlink leaves its directory`，改用独立副本复跑。整段入口现固定到 E 延长排序等待、增加当前物体开关读回的提交。
- 首次 30 秒试跑缺临时归档内的 SPZ exporter，错误 `FileNotFoundError: .../tools/export_web3d.py` 与 `RuntimeError: SPZ exporter exited before acknowledgement`。补齐固定 D 提交自带的 tools/export_web3d.py 后，两档重跑通过。G 权重缺失和上游 403 的原始错误见 MODELS.md。
- C 基线 44acab85635c0da78707476ea033e10ffefb8a13，任务版本来自 8778786e27e8236cb0fd9c74fa99651e49b17ba8。后续 taskC 的 7f347a3e0904fe9c433c74c264bc125e7ea37b89 是 v7.3 作者原版任务，本报告对应用户指定的 v7.1。
- 完整差异及逐笔提交只涉及 cfsd/enhance/、reports/DIY-C/round7/。未发生合并或文件删除；只推送 exec/diy-c-enhance。远端 main 为 f85a15bfb09632c1699358f60fde584cc8795bbe。只读检出 Challenger_localVLM 为 51e79aa6a22c41a235eb5aaa765491e65f0dc685、localplanner 为 0e1fd0fff12f9fff7d55b174efd88a19e0cb7487、原 NVS-C 为 7407aa5d2149adcb812543d843635cff7bb9506a，三处已跟踪文件均干净。冻结清单 251 项核对，0 异常。C 既有测试 24 项通过，未连接实验室服务器或使用 GPU。
