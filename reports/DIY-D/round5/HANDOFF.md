# D 首批可运行演示

[动态预览](first/preview.gif) · [首中末图](first/first-middle-last.png) · [每个快照的观测截止、原片和 SPZ 哈希](first/frames.json)

本批使用固定第四轮程序合成路线，30 秒传感器时间、7 个真实导出的几何快照。图左是对应相机观测，图右按请求位姿对 DIY 体素点做最近深度投影；暗区缺少投影点。GIF 每块展示 650 ms，原始时间见逐帧标签。没有模型输出。

从成果检出根目录运行，Python 需要 NumPy、Pillow。上轮产物提交 49e3e865990d17ca057ccd5c7923146bf4f9a1a3，ZIP SHA-256 为 d05044f3984acd4afc4ecd36c07bd07df8466ac0c1a681eafd865cecd63b3f2d。

```bash
w=$(mktemp -d)
unzip -q reports/DIY-D/round4/live-dual-30.zip -d "$w/scene"
PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 python -m cfsd.geometry.demo "$w/scene" "$w/demo"
cmp "$w/demo/frames.json" reports/DIY-D/round5/first/frames.json
```

## StreetNVS 条件交接

[可直接送入读取器的 ZIP](street-conditions.zip) · [49 帧 CPU 验证及逐文件 SHA-256](street-synthetic.json) · [同步标定与原片指纹](synthetic-packet.json)

场景是上述合成路线的 s00049。真实采样的两张相机图均早于或等于截止；在请求的 49 帧横移轨迹上冻结该时刻地图。cond_rgb 是同视角 DIY 基线，metric.npz 保留轴向米制深度与布尔支持；目标真值视频字段留空。运行需要 FFmpeg 的 libx264rgb、Python NumPy、Pillow 和 OpenCV。读取器另需 PyAV 和 CPU PyTorch。

```bash
w=$(mktemp -d)
unzip -q reports/DIY-D/round4/live-dual-30.zip -d "$w/scene"
python -B -m cfsd.geometry.street_conditions "$w/scene" s00049 reports/DIY-D/round5/synthetic-packet.json "$w/conditions"
git clone -q --no-checkout https://github.com/tsihaolan-bit/StreetNVS "$w/street"
git -C "$w/street" checkout -q fd002eafa62589bd84d44f87e4fc8461fcec3354
PYTHONPATH="$w/street" python -B -m cfsd.geometry.tests.street_readback "$w/scene" s00049 "$w/conditions" "$w/verified.json"
cmp "$w/verified.json" reports/DIY-D/round5/street-synthetic.json
```

## 连续实录交接给 E、C

B 的 fc6f12640153fb78994b221aff4d00dba42a335d 提供 AZIMUT-3 室内机器人单相机记录。已用同一输入实跑 198 个建图批次、29.987 秒，导出 7 个含相机原片、米制 PLY/SPZ、历史截止、支持掩码和位姿的快照。首、中、末分别有 7,133、65,000、65,000 个点。[逐快照源与 SPZ 哈希](robot-frames.json)

从 D 检出根目录运行以下命令。打开生成的 mapped/demo/preview.gif；要查看输入细节可打开 mapped/scene/build/s00098/source.json。E 的实时入口可指向 mapped/live，离线消费者使用 mapped/scene。C 的独立时间留出在 robot/evaluation。映射时仅传 robot/rig。该公开 ROS 示例包未声明媒体再分发许可，实录原片、派生图像与地图由命令在本地生成。[官方示例](https://github.com/introlab/rtabmap_ros/releases/tag/0.23.13)

```bash
w=$(mktemp -d)/r5
bash cfsd/geometry/round5_robot.sh "$w"
# 已有示例包时，可在命令末尾附上 /path/to/demo_mapping_bag.zip
```

当前 street-conditions.zip 已按上游导出规范修正视频掩码，黑色是已观测、白色是未知，metric.npz 中 support=True 表示已观测。首版 f231fb4 的视频掩码反向。固定 C 06d3603b913e3945e58b4c173f49eea7cd27f676 的独立检查，直接读取修正后的合成和实录包，分别检查 125,440 和 3,763,200 个像素，原输入错位均为零。[合成复验](street-synthetic-gate.json) · [实录复验](street-real-gate.json)
