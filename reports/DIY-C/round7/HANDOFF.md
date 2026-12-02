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
