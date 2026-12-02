# D → G、C、E、A · KITTI 0009 离线原版 3DGS 输入

CPU 可直接读取本目录的 [48,000 点 SPZ](geometry-fixed/static.spz) 与 [120,000 点 SPZ](geometry-high/static.spz)，各自的同目录 timeline 包含 41 个 CAM02 机位。两份均为纯几何，无学习或补全，限完整片段离线视图。R6 实时入口继续用独立的 cutoff-r6/live。共同传感器窗 5.155388179 秒。原片、地图和模型输出分别保存。

在本提交的 D 检出根目录，用 Python 3.11+、NumPy、Pillow、Git 和 Bash 复建。首次运行按固定 B 提交获取 KITTI 小片段，也可将已有的 B observed 路径作为第二参数。输出路径须为新目录。观察输入和输出文件指纹见 [fixed](input-fixed.json) 和 [high](input-high.json)。

```bash
bash cfsd/geometry/round7_prepare.sh /tmp/d7-input
```

G 使用本机 RTX 4090 的 Linux 或 WSL2 CUDA 环境（原训练器导出使用符号链接）。需兼容的 CUDA PyTorch、gsplat MCMCStrategy、OpenCV、transformers 和本机已缓存的 nvidia/segformer-b3-finetuned-ade-512-512 权重；训练器用其屏蔽动态和天空。两档请复用同一环境和模型修订。训练分辨率 621×188，每档 1,500 步、点初始化与上限相同、NumPy/Torch 种子 0、原版 RGB SH0、无 Difix；41 张 CAM02 中 37 张用于梯度、4 张用作内部监测。这 4 张参与过几何初始化，因此内部 PSNR 不能用作外部留出成绩。10 张时间留出及 CAM03 像素与衍生量均未进入输入。输入及权重准备时间另计。

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
set -o pipefail
w=/tmp/d7-input
for tier in fixed high; do
  timeout --kill-after=30s 30m python -m cfsd.geometry.round7_train "$w/offline-$tier" "$w/4090-$tier" 2>&1 | tee "$w/4090-$tier.log" || break
done
```

每档输出 trained/static.npz（米、线性三轴尺度、wxyz 四元数、概率 opacity），trained-web/static.spz、trained-web/timeline.json、掩码预览、内部验证图和训练 JSON。launch.json 含版本与实参；training-resources.json 含墙钟和 PyTorch 峰值显存；delivery.json 含精确大小、摘要。导出固定 0.6 m 最大尺度、距轨迹 36 m、原版自车走廊裁剪。训练后低 opacity 可被剔除，因此按初始预算和最终保留数分别报告。训练同时更新位置、尺度、旋转、颜色和不透明度；同预算训练差值代表整套拟合效果。

失败时保留日志与部分目录，使用本目录对应 geometry-*/static.spz 和 timeline.json 接续；重试另取新输出目录。保存 G 的训练提交和硬件渲染证据供 C 同视角评测，原片与米制历史地图独立保留。数据来自 KITTI CAM02、Velodyne HDL-64E、OXTS 同号位姿，无逐点去畸变，数据及衍生地图遵循 [KITTI 非商业许可](KITTI-NOTICE.txt)。项目代码 Apache-2.0；SegFormer 仅用于非商业遮罩，遵循仓库 LICENSES.md。
