# 给 G 的首份 CAM03 离线短片

从本提交的 C 成果分支根目录运行。KITTI Raw 0009 固定 B 输入 38f209164a8915bd48eae9975c00770b5e985218。9 个 CAM03 实拍目标位于原始索引 4、9、14、19、24、29、34、39、44；所有目标同一右相机，计分真值单独由 C 保存。G 只取 anyview/ 和 anyview-read.json。每个条件源为当时已就绪的最近允许 CAM02 建图曝光，视频模型可看到后段源，只标作离线生成。像素坐标为原始整数中心，位姿为米制相机到世界，原生 1242×375，AnyView 官方输出 576×160。

```bash
# C / 数据准备机，私有 Python 3.12 环境需要 numpy、Pillow、av、imageio、opencv-python-headless、CPU torch、ffmpeg
# ANY 为已检出 11b7189e81087017265a72777a409896ea9f4098 的 TRI-ML/AnyView-DVS；可在 prepare 末尾追加已有 B 包根目录
W=/tmp/c7-cam03
bash cfsd/enhance/round7_prepare.sh "$W" anyview
python -B -m cfsd.enhance.round7_check "$W/kitti" "$W/anyview" "$ANY" "$W/anyview-read.json"
# 只传以下包；无需传观测原库、评测照片或时间留出像素
tar -C "$W" -cf "$W/anyview-transfer.tar" anyview anyview-read.json
# G 的原版 AnyView GPU 环境，在分配的单卡上运行；选择一个新的结果目录
export CUDA_VISIBLE_DEVICES="$ALLOCATED_GPU"
python -B -m cfsd.enhance.round7_infer "$W/anyview" "$ANY" "$W/anyview-gpu" "$W/anyview-read.json"
```

云端已跑通官方 load_episode、相机重锚定和 CPU Plücker 射线。窗口 SHA-256 为 72c1f3672f49e36c4af0ab678305884e61359c87c013c665590676744737a649，纯 DIY 的 anyview/diy/diy.mp4 为 c560c8659f888350342ca8a673c6deec0dd5facc9bdddb9c3a36177497bc6b19。CPU 包约 28.3 MB；原版三份权重合计约 4.46 GB，官方 41 帧示例约 7 GB 显存，本 9 帧的峰值由 G 实测。环境安装、权重与媒体分开计量。AnyView 代码 CC BY-NC 4.0，模型适用 NVIDIA Open Model License；KITTI 样例 CC BY-NC-SA 3.0，用于本地复跑。[上游许可与用量](https://github.com/TRI-ML/AnyView-DVS/blob/11b7189e81087017265a72777a409896ea9f4098/README.md) · [本次 CPU 读取](evidence/anyview-read.json)

GPU 成功产出 pred.mp4、info.json、独立的 layer.json 和 selection.json；选择文件记录权重 SHA、墙钟和 PyTorch 峰值。缺权重时原命令返回 FileNotFoundError，selection.json 指向同一纯 DIY 输出。G 将新结果目录交回 C；CAM03 原片、有效深度、地图及观测掩码独立保存。9 帧均属 49 个真实 CAM03 时刻的子集，StreetNVS 需要独立的 49 帧输入。

## 双模型共用实拍目标的更新入口

B 提供 39 个窗内观测位姿，D 另交原始时间留出的位姿。合用两份封存元数据后，9/49 帧均为实拍轨迹；两者可比的 9 帧均为时间留出。准备过程只读 B 的 observed/ 和两组的位姿，独立 CAM03 照片与真值深度留在评测端。窗口含后续 CAM02 上下文，供离线比较。StreetNVS 原版固定 fd002eafa62589bd84d44f87e4fc8461fcec3354，832×480。上游给出的 81 帧推荐值为至少 64 GB 显存；49 帧在 4090 上的耗时、峰值和成功率待 G 实测。AnyView 资源见首份交付。

```bash
# C 或 G 的数据准备机；OBS 指向 B 第六轮 observed/，ANY 和 STREET 是相应固定上游工作树
bash cfsd/enhance/round7_g_inputs.sh /tmp/g-c7-any "$OBS" anyview "$ANY"
bash cfsd/enhance/round7_g_inputs.sh /tmp/g-c7-street "$OBS" street "$STREET"
# 给 G 传输方法同首份交付。本行在 G 的原版环境中执行；示例为 Street
python -B -m cfsd.enhance.round7_infer /tmp/g-c7-street/street "$STREET" /tmp/street-gpu /tmp/g-c7-street/street-read.json
python -B -m cfsd.enhance.round7_export /tmp/g-c7-street/street /tmp/street-gpu /tmp/street-review
```

AnyView 窗口 SHA-256 为 6fbdecc2dc79176bd8c7ea79849120855b1c2f18b74bdddc8d786648a7947f34（28,268,490 字节），Street 为 29f1319c77e1196282445b1942faef180697c91cb8ea032f4c4c36d567522571（198,297,462 字节）。B 独立模式在准备命令末尾加 b-only；其中 Street 的 10 个规划位姿不参加实拍评分。代码和媒体沿用各自上游许可。Street 权重使用前须按模型发布页许可取得。[Street 原版说明](https://github.com/tsihaolan-bit/StreetNVS/tree/fd002eafa62589bd84d44f87e4fc8461fcec3354)
