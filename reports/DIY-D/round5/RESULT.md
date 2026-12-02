# DIY-P0-D-005 · 连续观测重建与 CPU 对照

Agent D，v5.0。任务提交 `12001675e8883537cc345cc877f2fcb2b0e8cf63`，开发基线 `10dd1d6e25afc84a4121699d2fb38f39aba9124f`，成果分支 `exec/diy-d-geometry`。最终验收代码及下游交换包固定在 D 的 `404ccece019d5bf4d0bf4d22f962f45c495c7080`。

[看连续道路演示](road/preview.gif) · [首中末对照](road/first-middle-last.png) · [室内机器人一键复跑](HANDOFF.md) · [直接下载三份米制道路地图](road/checkpoints.zip) · [发布文件的 SHA-256](SHA256SUMS)

| 观测 | 实际建图与留出 | 结果 |
|---|---|---|
| B 正式交付的 AZIMUT-3 室内移动机器人 | 29.986567 秒、247 次原生 640×480 RGB-D 曝光。198 帧建图、49 帧时间留出 | 7 个可切换快照。E 读完 198 张原片和 201 个回放刻度，最终序号 197，拒收 0。C 在 512,467 个共同支持像素上测得轴向深度 MAE 0.153 m，RGB MAE 19.95/255。全图支持率 3.887%。 |
| D 独立补测的 KITTI 实车道路 | 序列 04 第 0–50 帧，5.207869 秒，1226×370 彩色相机＋同步 Velodyne。41 帧建图、10 帧时间留出 | 9 个快照。17,270 个共同支持像素的加权深度 MAE 2.444 m，留出全图未知率 95.292%。前车和远处表面有明显重影和孔洞。 |
| B 固定版本合成道路 | 完整 5/30 秒、10 Hz、双观测相机、独立评测相机，两种原生分辨率 | 10 次预算运行全部离线完成。优化保持逐快照几何一致，所有配置仍有 100 ms 时限未达标的批次。 |

### 真实观测与跨组复核

机器人使用 IntRoLab 官方 RTAB-Map ROS 0.23.13 单个示例包，ZIP SHA-256 为 `efed08b29c3196e095f5e54d1bb0020c25b7126b2cf5b6c52f4db79d9ac53b8b`。B 用 OpenNI 配准 RGB-D、原始消息时钟、轮式里程计及头部 TF 计算每帧位姿。30 秒内移动 12.433 m，最大 RGB 间隔 168.010 ms，RGB/深度最大时差 18.671 ms。轮式里程计有漂移，未使用独立 2D 激光。RTAB-Map ROS 代码为 BSD-3-Clause，官方示例未附独立媒体再分发许可，原片、GIF、PLY/SPZ 均可在私有目录生成。[官方示例](https://github.com/introlab/rtabmap_ros/releases/tag/0.23.13) · [B 输入与校验](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/fc6f12640153fb78994b221aff4d00dba42a335d/reports/DIY-B/round5/HANDOFF.md)

B 发布版 `fc6f12640153fb78994b221aff4d00dba42a335d` 与 D 首份实录版 `89f1d817f6f9a35c2e5d02ea3de9cfb9abe6faf1` 联调。建图、留出目录索引分别为 `5367977d486ac351f7e0aa64d6baf882482dd498ec98e7114735fb98ba3bee58`、`9286a5952c0567ac386935cb24ef2af4909ea97d6b0c1501361230624f0c11b0`。只将 B 的建图 Rig 交给 D；评测脚本在地图封存后读取留出。首、中、末分别有 7,133、65,000、65,000 个点。各快照提供源图、米制 PLY/SPZ、相机位姿、时钟、观测截止及视角支持。中段 PLY SHA-256 为 `6a7ead146deee39425df0799eeb780327d08b3ff0bd32145812705e53b7f1c31`。最终索引 SHA-256 为 `3862dffeb3d361908e4b0f1e20a90a09a58649ddee596e7f12894243fc5422ab`。[原片与 SPZ 哈希](robot-frames.json)

D 将序号 98 以后的 99 个包的 RGB 全部替换，深度缩至 75%，重新计算载荷哈希并从头重建。截止到 s00098 的四组 build 与 web 完整文件树逐字节相同，中段 StreetNVS 条件目录也逐文件相同；最终 SPZ 从 `5fbfd858…` 变为 `7219a8b2…`。C 的 `06d3603b913e3945e58b4c173f49eea7cd27f676` 和 E 的 `be6949d7fda82ce8318fed614706c7bbbc5c51af` 在相同 B 输入和 D 封存几何上复核。每个时间留出均使用 RGB 与深度曝光前已发布的最近快照。15,052,800 个留出像素里有 11,376,419 个有效参考深度，地图投影支持 585,082 个。以 ±5 cm 比对，共同支持中 158,598 个一致、159,753 个投影在参考表面后方、194,116 个在前方。七次 E 同机位对照比较的是建图曝光。浏览器交互另由 E 在相同输入、不同点预算及六个快照上测试。[D 的逐帧留出与因果复验](real-peers.json) · [E 在 D 七个快照的实际读回](e-same-camera.json) · [E 的浏览器记录](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/be6949d7fda82ce8318fed614706c7bbbc5c51af/reports/DIY-E/round5/HANDOFF.md)

KITTI 补测在 `2ad89090f37d74dcb78c8d156aba5e3011bd09dd` 首发，使用公开小切片的固定文件，依据 P2、Tr 将 Velodyne 最近点配准到彩色相机，用 odometry 的 04.txt 将各帧置于同一米制世界。时间来自 times.txt。首、中、末的地图点数为 12,910／120,000／120,000。缺逐点扫描时间与运动物体标签，移动前车的回波参与静态融合。GIF SHA-256 为 `a413791154c19b0d3f6955bee658f7690b5f6bbd11fb8c954e28a1635968ad6e`，105 个源文件清单的 SHA-256 为 `b03787c814552d4cebf7124bdf398f32409e5ea95675ef5316318a523aedb6f7`。道路派生媒体按 KITTI CC BY-NC-SA 3.0 提供。[数据来源、署名、许可及复跑](road/README.md) · [留出误差](road/evaluation.json)

### 合成道路的 CPU 预算

B 源版本 `3c2353bb67bbac948759522b62a7aa6044884ce1` 重新生成 320×240 与 640×480 双相机数据，未对低分辨率图像放大。两种建图目录的索引 SHA-256 分别为 `3ff88e3cc5cf05169c95dbd35f905a400cc2b133c8a0af67a1ef7ffe7aa03d57` 与 `695c2e1ebcd52fe8c1f5888df9d9d14a563f81712e276d00792251e10175e41d`；对应独立参考为 `c08782d33e753eadc84d7396d182cdd6c05a20c3868c85b23b495641e8037ab5` 与 `905143925f97ebc866f6d4cf06e835bf5765fede99e69061a6a0114243e5d87d`。参考相机曝光晚于快照截止 5 ms。

同配置 A/B 只切换体素分组键。默认用三列坐标，`--packed` 将有界整数网格按原字典序编码为单个整数，跨度乘积超出 int64 时自动走原路径。点位置、颜色、累计权重和距离淘汰策略相同。双路各限 10,000 样本，30,000 体素；高密度各限 400,000 样本，150,000 体素，统一体素边长 2.5 cm。每次用单工作进程从已落盘的包按 10 Hz 注入；这张表只代表云 CPU 消费端。一次实测，Xeon Platinum 8573C，单线程 BLAS，宿主 cgroup CPU 配额为 4 核，墙钟受负载影响。处理累计时间包含日志、状态及原片落盘等开销。等待 P95 从名义到达到开始处理，超时从名义到达到 ACK 超过 100 ms 计数，RSS 取父或子进程单进程峰值的较大值。

| 原生输入 | 分组 | 解码＋反投影 s | 融合 s | 导出 s | 处理合计 s | 主动等包 s | 排队 P95 ms | 服务 P95 ms | 超时/批次 | 峰值 MiB |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 320×240 / 5s | 默认 | 0.50 | 3.75 | 0.54 | 5.15 | 0.25 | 148 | 165 | 31/50 | 40.8 |
| 320×240 / 5s | 单整数 | 0.71 | 1.33 | 0.55 | 2.99 | 2.22 | 100 | 124 | 9/50 | 39.7 |
| 320×240 / 30s | 默认 | 3.15 | 23.23 | 2.31 | 31.01 | 0.00 | 1564 | 119 | 300/300 | 49.6 |
| 320×240 / 30s | 单整数 | 3.30 | 6.70 | 2.03 | 14.60 | 15.67 | 168 | 62 | 33/300 | 47.4 |
| 640×480 / 5s | 默认 | 1.12 | 3.71 | 0.70 | 5.86 | 0.00 | 463 | 142 | 50/50 | 44.8 |
| 640×480 / 5s | 单整数 | 1.04 | 0.95 | 0.64 | 2.92 | 2.37 | 110 | 74 | 6/50 | 44.3 |
| 640×480 / 30s | 默认 | 6.05 | 21.83 | 2.81 | 32.85 | 0.00 | 2974 | 122 | 300/300 | 49.7 |
| 640×480 / 30s | 单整数 | 6.73 | 6.25 | 2.57 | 17.87 | 12.52 | 285 | 69 | 47/300 | 51.2 |
| 高密度 640×480 / 5s | 默认 | 4.37 | 62.00 | 1.83 | 69.46 | 0.00 | 58805 | 2072 | 50/50 | 135.3 |
| 高密度 640×480 / 5s | 单整数 | 3.81 | 10.79 | 1.52 | 16.84 | 0.00 | 10514 | 385 | 50/50 | 140.4 |

同一输入上两种分组的所有快照均通过 PLY、SPZ、PNG、米制深度数组的逐文件哈希比较。表中为末快照在留出相机处的分母，全部快照及哈希见 [budget.json](budget.json)。

| 输入 | 已采样 | 丢弃有效样本 | 累计淘汰体素 | 末帧未知 | 共同支持像素 | MAE / P95 m |
|---|---:|---:|---:|---:|---:|---|
| 320x240-50 | 1,000,000 | 5,053,663 | 876,616 | 100.0000% | 0 | 无交集 |
| 320x240-300 | 6,000,000 | 34,488,933 | 4,858,487 | 98.5612% | 1105 | 0.0084 / 0.0049 |
| 640x480-50 | 1,000,000 | 23,214,400 | 866,200 | 99.9987% | 4 | 0.0038 / 0.0062 |
| 640x480-300 | 6,000,000 | 155,954,314 | 4,771,205 | 99.5866% | 1270 | 0.0039 / 0.0027 |
| dense | 24,214,400 | 0 | 9,176,015 | 89.6403% | 31825 | 0.4507 / 3.8275 |

R4 高密度前七批曾耗时 10.41 秒。本轮 640×480、相同点与采样上限的前七批默认耗时 9.60 秒，单整数耗时 2.95 秒；50 批总服务时间从 69.46 秒降到 16.84 秒。低密度档的有效样本丢弃数没有下降。空间容量用尽后优先保留当前相机近处体素，侧向留出可能没有支持。640×480 的 5 秒末快照从有界档的 4 个共同像素增至高密度档的 31,825 个；两者误差的分母不同。优化可缩短融合时间，磁盘持久化、反投影和快照导出依然占用时限。合成数据是 B 发布代码生成的程序场景，无实车或 Isaac 观测。

### StreetNVS 与 AnyView-DVS

D 条件导出固定一张历史地图，沿截止时刻已知的相机右轴规划 0–0.6 m 横移，10 Hz、49 帧。每个目标时刻共用同一份冻结几何，同视角输出 DIY 彩色点投影、米制深度、布尔支持与 StreetNVS 条件。原片 SHA、前视相机、K、源相机位姿及参考时间逐个绑定。官方读取器需要的首图来自截止时刻可用的原片，目标视频字段为空，真实单相机的参考只有一张。为适配读取器，静态参考位姿数组重复 49 次，元数据保留该参考的单次曝光。DIY 重建深度来自机器人 RGB-D 或 KITTI 彩色化点云，容器内的投影深度不包含新的激光回波。

固定项目 fork `fd002eafa62589bd84d44f87e4fc8461fcec3354` 的 `streetnvs.data.load_sample` 实跑三套输入。逐帧复算外参、整数中心 K、最近点、视野裁切、序列归一化 JET 和未知掩码，核对实际读回的参考图。相机 JSON 为米制 OpenCV RDF 的 cam2world，加载器内部平移乘 0.1，再相对第一帧归一化。机器人中段轨迹的第 24 帧，像素 (206,145) 有 7 个投影点，最近 4.15038 m、最远 4.83932 m，文件记录 4.15038 m。道路同一轨迹帧的一个像素有 13 个候选，记录最近的 4.35474 m。初版 f231fb4 掩码全部反向，C 找出 125,440 个错误；修复后 C 对合成、机器人、道路原始输入的 125,440／3,763,200／1,520,960 个掩码值均报零错位。视频黑色为已观测、白色为未知，数值数组 support=True 为已观测。ZIP 含 metadata_cond.csv、camera_data.json、depth_normalization.json、参考图与视频、同视角条件和 metric.npz。[合成条件包](street-conditions.zip) · [机器人读回](street-real.json) · [道路读回](street-road.json) · [C 掩码复验](street-road-gate.json)

还在相同 B 实录上直接运行了固定 C 的两个输入生成器及原生 CPU 读取入口。此项使用真实时间留出的机位轨迹；前段 41 个目标时刻逐条匹配，范围 1368730063896257873–1368730088377410302 ns。StreetNVS 再使用 8 个目标时刻，末时刻 1368730093179662789 ns。两者的输入采样索引与源画面哈希均可在重建的 window.json 查阅。AnyView-DVS 固定 `11b7189e81087017265a72777a409896ea9f4098`，实跑 scripts.infer.load_episode、相机归一化与 Plücker 射线。41 帧，输入/目标尺寸 480×640，CPU 射线渲染格 432×576，尺度 0.125，246 个见证分量最大绝对误差 0.00195。真实目标 RGB 保持独立。两套读取前后的活动输出始终为纯 DIY 机器人 GIF，SHA-256 `bb934a9fb5931705f4d0633686bbc3accc0b9823c9172402c6df88fe6f62c13e`。两模型的画质、显存、推理速度均未测。[StreetNVS 联调记录](c-street.json) · [AnyView 联调记录](c-anyview.json)

### 复跑

在 D 成果分支仓库根目录执行。CPU 建图实测 Python 3.12.14、NumPy 2.3.5、Pillow 13.0.0。机器人脚本在私有 venv 内安装 B 的 rosbags 0.11.3。校验哈希前尽量使用相同的编码器和依赖版本。每次指定新的输出目录，原始 KITTI 文件及官方机器人 ZIP 可缓存复用。

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
w=$(mktemp -d)
python -m cfsd.geometry.road_clip "$w/road-raw" "$w/road"
cmp "$w/road/checkpoints.zip" reports/DIY-D/round5/road/checkpoints.zip
cmp "$w/road/evaluation.json" reports/DIY-D/round5/road/evaluation.json
bash cfsd/geometry/round5_robot.sh "$w/robot-run"
bash cfsd/geometry/round5_budget.sh "$w/bench"
python -m unittest discover -s cfsd/geometry/tests -p 'test_*.py'
```

两个模型的 CPU 接口在另一个私有 venv 中实跑。FFmpeg 7.1.5 含 libx264rgb。下面的命令生成 D 实录条件、重建污染后的记录、调用 E 的查看器服务端和同机位比较器、调用 C 的留出评估与两种上游读取器。模型仓库单独克隆并锁到 SHA，读取步骤仅需代码。若使用已有环境，需能导入 scipy、torch、av、cv2、imageio。

```bash
python -m venv --system-site-packages "$w/model-cpu"
source "$w/model-cpu/bin/activate"
python -m pip install --index-url https://download.pytorch.org/whl/cpu 'torch==2.6.0+cpu'
python -m pip install 'numpy==2.5.5' 'Pillow==13.0.0' 'scipy==1.17.0' 'av==19.0.2' 'imageio==2.37.2' 'imageio-ffmpeg==0.6.0' 'opencv-python-headless==5.1.0.95'
bash cfsd/geometry/round5_peers.sh "$w/robot-run" "$w/peers"
cmp "$w/peers/peers.json" reports/DIY-D/round5/real-peers.json
cmp "$w/peers/d-street.json" reports/DIY-D/round5/street-real.json
python -m cfsd.geometry.street_conditions "$w/road/scene" s00020 "$w/road/bindings/s00020.json" "$w/road-condition"
PYTHONPATH="$w/peers/street" python -m cfsd.geometry.tests.street_readback "$w/road/scene" s00020 "$w/road-condition" "$w/street-road.json"
cmp "$w/street-road.json" reports/DIY-D/round5/street-road.json
```

实录场景首中末的相机原片、米制 PLY/SPZ、支持与位姿可在本地 `mapped/scene/build`、`mapped/scene/web` 和 `mapped/bindings` 中读取。道路另附含三份原片、米制 PLY/SPZ、K、位姿及该次扫描支持的可下载交换包。[道路首中末交换包](road/checkpoints.zip) · [发布文件指纹](SHA256SUMS)

### 发布复核

干净检出通过 15 项单元测试，并使用相同 105 个固定输入重建 KITTI。首中末交换 ZIP 的 SHA-256 为 `bd3ef2cd58d859b4f0bdb11fef999945b8cc4f02bcdabd5c309ffbb5f87fab88`。机器人一键命令从官方示例 ZIP 独立重建成功；C/E 联调脚本输出的评测、原生读取、同机位对照、掩码报告均与发布记录相同。首批合成演示提交 `2efeabbad02b3212e1bec7cf2fb1a2e7a8d34ade` 保留可复跑。相对本轮与累计基线核查了路径范围，首至四轮报告保留。

### 失败项和本机验收

- 640×480 有界 30 秒档有 47/300 批超出 100 ms；高密度 5 秒档 50/50 批超时。离线完成与实时通过分别计数。320×240 有界 5 秒末帧参考交集为零，误差留空。KITTI 留出 MAE 2.444 m，无法据此确认稀疏遮挡区。
- 直接访问 KITTI 官方 S3 示例时，`curl -fsSI https://s3.eu-central-1.amazonaws.com/avg-kitti/raw_data/2011_09_26_drive_0001/2011_09_26_drive_0001_sync.zip` 返回 `curl: (22) The requested URL returned error: 403`。最终道路输入改用注明出处的固定序列 04 切片，顺序验证 105 个文件。道路初测 `python -m cfsd.geometry.road_clip /tmp/d5/kitti/raw /tmp/d5/kitti/out` 报 `ValueError: unknown projection filter`，改用现有 z_buffer 配置后重跑全部 51 帧。
- 一次在前置建图尚未结束时启动联调，命令 `bash cfsd/geometry/round5_peers.sh /tmp/d5/hand-run /tmp/d5/all-peers` 返回 `FileNotFoundError: [Errno 2] No such file or directory: '/tmp/d5/hand-run/robot/rig/observations.json'`。改用建图完成的目录并按上述顺序复跑，两条脚本均成功。
- StreetNVS 非法窗口返回 `Supported clip lengths are 49 and 81 frames`；向 41 帧 AnyView 输入索取 42 帧返回 `<episode> has 41 frames, need 42`。记录的缺失权重、依赖和活动 DIY 文件见两个 CPU 报告。这两项负例按预期失败。StreetNVS 项目 fork 代码 Apache-2.0，应单独核对其模型、Wan 权重及使用条件。AnyView 的 TRI 代码 CC BY-NC 4.0，权重另受非商业条件及 NVIDIA Open Model License 约束。[StreetNVS](https://github.com/tsihaolan-bit/StreetNVS/tree/fd002eafa62589bd84d44f87e4fc8461fcec3354) · [AnyView 条款](https://github.com/TRI-ML/AnyView-DVS/blob/11b7189e81087017265a72777a409896ea9f4098/LICENSE)
- 本机后续验收分两步。先按 E 的入口打开 B 的 30 秒实录，在首、中、末同机位切换原片与几何并检查延迟、遮挡、未知区和最后一次交互，再用获准显卡和已获许可权重分别运行 StreetNVS／AnyView 于锁定窗口，记录峰值显存、推理耗时、共同支持上的 RGB/深度或感知指标及未知区显示。保留原始 DIY 和独立图层。实机图形时延、Isaac 录包、Vulkan/DLSS 和 GPU 推理均待测。
