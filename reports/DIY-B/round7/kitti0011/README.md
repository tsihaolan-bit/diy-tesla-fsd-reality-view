# KITTI Raw 0011 · 原速传感器复现

[下载 MP4](kitti0011.mp4)

实际序列 `2011_09_26_drive_0011_sync`，原始采集帧 24–84，共 61 组。两路彩色相机提供外观，灰度双目与 Velodyne 为几何提供深度，OXTS 提供自车位姿。OXTS 记录的行驶距离为 64.67 米。输出为 960×540 H.264，时长 6.314064 秒，跟车逐步转至约 18° 侧后视角。生成耗时 1017.13 秒，其中公网读取与传感器封装 57.94 秒，渲染与编码 959.20 秒。实测设备为云端 Intel Xeon Platinum 8573C，渲染配置为 3 线程，计时从数据读取开始，权重与依赖已预备。

逐帧解码 61 帧，零丢帧。首末采集时戳跨度 6.210860 秒，视频逐帧时间戳相对传感器组的最大偏差为 0.494 微秒。首帧可见建图冷启动，随后路面、树木、路边建筑和车辆逐步出现，远处和遮挡区域可见空洞。MP4 SHA-256 为 `a960d091b4c82e5196c16e7f89f1029790cbeeb1efa436fc7be18900aeaef454`。

原定 0005。KITTI 官方同步 ZIP、标定 ZIP 和已找到的 0005 公开镜像均返回 HTTP 403，当前环境的域名开放申请未完成。改用同日 0011 的固定公开镜像，输入索引 SHA-256 为 `322f3b6a8e8e2273518247830bea7b11bfed625e20ef56cf729b3b8118080657`。 [0011 定版数据与标定](https://github.com/hsuchyisee/FYP/tree/a8dadb9418080d4fa579d9f8e327c68c5aab91f6/2011_09_26) · [0005 官方同步 ZIP](https://s3.eu-central-1.amazonaws.com/avg-kitti/raw_data/2011_09_26_drive_0005/2011_09_26_drive_0005_sync.zip) · [0005 公开镜像页](https://huggingface.co/datasets/JiaHWang/eval/blob/main/2011_09_26_drive_0005_sync.zip)

## 复跑

在 B 检出根目录运行，使用独立 CPU Python 环境，依赖 PyTorch、OpenCV、NumPy、SciPy、pandas、Pillow、PyAV、PyYAML、transformers 4.57.6 和 safetensors 0.8.0。

```bash
repo=$PWD
w=$(mktemp -d)
c=010c61e9d97a27148e90fc00078ba4f49e6b083a
git fetch --no-tags origin "$c"
git show "$c:cfsd/enhance/open_reality_view/weights.py" > "$w/weights.py"
git clone --quiet --no-checkout https://github.com/niconielsen32/open-reality-view "$w/up"
git -C "$w/up" checkout --quiet --detach cc9fc1d8308c6a20b905f36d86b42f77a170573f
export RV_DEVICE=cpu RV_CPU_THREADS=3 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=3
python -B -m cfsd.sensors.kitti_multisensor --output "$w/input" \
  --raw-url https://raw.githubusercontent.com/hsuchyisee/FYP/a8dadb9418080d4fa579d9f8e327c68c5aab91f6/2011_09_26 \
  --sequence 2011_09_26_drive_0011_sync --start-frame 24 --frame-count 61
python -B "$w/weights.py" "$w"
(cd "$w" && PYTHONPATH="$repo" HF_HUB_OFFLINE=1 python -B -m cfsd.sensors.kitti_road_video \
  "$w/up" "$w/input" "$w/kitti0011.mp4")
```

已解压其他同步序列时，生成入口可改用 `--raw-dir /path/to/2011_09_26_drive_0005_sync`，当日标定放在该目录的上一级。渲染入口从输入读取序列 ID 和缓存参数。

KITTI Raw 数据及派生视频按 CC BY-NC-SA 3.0 使用。数据署名 Andreas Geiger、Philip Lenz、Christoph Stiller、Raquel Urtasun 与 KITTI Vision Benchmark Suite，视频内含署名。Open Reality View 使用 PolyForm Noncommercial 1.0.0，Depth Anything V2 Small 使用 Apache 2.0。Required Notice: Copyright (c) 2026 Nicolai Nielsen (https://github.com/niconielsen32). Commercial use requires a separate licence from the copyright holder. [KITTI](https://www.cvlibs.net/datasets/kitti/) · [数据许可](https://creativecommons.org/licenses/by-nc-sa/3.0/) · [上游许可](https://github.com/niconielsen32/open-reality-view/blob/cc9fc1d8308c6a20b905f36d86b42f77a170573f/LICENSE)
