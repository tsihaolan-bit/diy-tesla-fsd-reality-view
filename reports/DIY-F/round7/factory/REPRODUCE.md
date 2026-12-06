# 在 F 笔记本复跑工厂环视

从工作区根目录复跑新版机位，复用已经训练和导出的 `f-private/factory/train30000/map.spz`。下面三次采集依次在本机显卡执行。最后一条从实际渲染图跟踪车顶，并生成同机位局部对照。

```powershell
$p=(Resolve-Path f-private/kitti-v75/env/Scripts/python.exe).Path
$s=(Resolve-Path agent-f/cfsd/neural-graphics).Path
$r=(Resolve-Path agent-f/reports/DIY-F/round7/factory).Path
foreach ($mode in @('native','srq')) {
    & $p -Bu "$s/factory_follow.py" f-private $mode
    & $p -Bu "$s/factory_movie.py" f-private train30000 $mode "$r/factory-follow-$mode.mp4" --folder "follow-$mode"
}
& $p -Bu "$s/factory_follow.py" f-private snap-control
& $p -Bu "$s/factory_roof_track.py" f-private/factory/train30000 follow-snap-control follow-native follow-srq --comparison "$r/factory-follow-jitter.mp4"
```

从工作区根目录运行以下 PowerShell 命令。Python、CUDA 扩展、FFmpeg 和 Vulkan 可执行文件均沿用 KITTI 阶段的 F 私有环境。首个可播放的原生基线在 `e79bcc779060de61717dbb58f2806936136b5ab3`。输入校验值、逐包大小、融合和原生采集记录见 [inputs.json](inputs.json)。

```powershell
$env:PYTHONUTF8='1'
$env:OMP_NUM_THREADS='4'
$p=(Resolve-Path f-private/kitti-v75/env/Scripts/python.exe).Path
$s=(Resolve-Path agent-f/cfsd/neural-graphics).Path
$r=(Resolve-Path agent-f/reports/DIY-F/round7/factory).Path
& $p -Bu "$s/factory_fetch.py" f-private/factory/raw
& $p -Bu "$s/factory_map.py" f-private
& $p -Bu "$s/factory_capture.py" f-private baseline native
& $p -Bu "$s/factory_movie.py" f-private baseline native "$r/factory-native-baseline.mp4"
& $p -Bu "$s/factory_train.py" f-private 30000 --init 550000 --cap 800000 --scale 1
& $p -Bu "$s/factory_eval.py" f-private baseline train1000 train4000 train12000 train30000
```

固定 `factory_eval.py` 输出的候选版本，将下列 `$stage` 设为本轮 RESULT.md 所列版本。`$stage` 的 1,000、4,000 和 12,000 步候选均来自同一次训练的中途导出。

```powershell
$stage='train30000'
& $p -Bu "$s/factory_capture.py" f-private $stage native
& $p -Bu "$s/factory_capture.py" f-private $stage srq
& $p -Bu "$s/factory_detail.py" f-private/factory baseline/native "$stage/native" "$stage/srq"
# 将 mode 换成 RESULT.md 选出的 native 或 srq。
$mode='native'
& $p -Bu "$s/factory_movie.py" f-private $stage $mode "$r/factory-best.mp4"
& $p -Bu "$s/factory_movie.py" f-private $stage $mode "$r/factory-comparison.mp4" --compare
```

如需复现整卡采样，在独立终端于渲染、训练期间运行下面第一条命令，结束时用 Ctrl+C 停止采样。第二条命令在上述 Python 终端运行，汇总本轮测量、裁图与成片哈希。

```powershell
nvidia-smi --query-gpu=timestamp,memory.used,utilization.gpu,temperature.gpu,power.draw --format=csv,noheader,nounits -l 3 -f f-private/factory/gpu.csv
& $p -Bu "$s/factory_evidence.py" f-private $r $stage $mode
```

若需运行原版 DIY 网页查看器，可将融合结果导出到同一私有站点。网页上的默认车辆、跟车距离来自作者道路演示。成片使用按工厂环境设置的小车示意和相机。

```powershell
& $p -Bu f-private/kitti-v75/diy/tools/export_web3d.py f-private/factory/bundle f-private/kitti-v75/site/factory-P1000 --no-front --max-mb 160
& $p -m http.server 8766 --bind 127.0.0.1 --directory f-private/kitti-v75/site
# 在浏览器打开 http://127.0.0.1:8766/viewer3d.html?d=factory-P1000
```

**坐标和训练输入。** 从每路独立的仿真光心位姿（平移与 xyzw 四元数）构造光学坐标到地图的变换。仿真 NED 世界转为前、左、上。每张原始彩色图 640×640，90° 针孔内参。按 OpenCV 原通道顺序将四字节 PNG 还原为 float32 米制轴向深度，光学投影用 DIY `rv.memory.unproject`。各个方向共同进入同一融合体素，调用 DIY `PointMemory.fuse_insert`。对三维激光返回做六向投影，接受与可见深度相差小于 10 cm 的返回，并取其对应颜色。激光轴顺序和符号用第一组模拟深度作交叉验证，文件中记录了采用的变换。原始 12 路 RGB-D 均完整保留。地图以原路径片段 32.0–50.5 秒每五次曝光取一次，成片使用 34.0–48.0 秒的邻近曝光作为原始 10 Hz 参考图与连续插值位姿。IMU 保存同窗时间和原始数值，轨迹使用模拟器位姿。

**素材与许可。** 传感器、深度、位姿和环境都来自 CMU 仿真序列。没有使用整厂真值点云。橙色差速小车是 F 绘制的位姿标记。DIY 学习目标、优化器、MCMC 和照片掩码沿用原实现，F 包装器增加 Unicode 文件路径支持、加载私有编译扩展和中间地图导出。[CMU 数据与 CC BY 4.0 许可](https://huggingface.co/datasets/theairlabcmu/TartanGround/tree/388faf9c800568cfc6828fa47e063f8369397eb3/AbandonedFactory2/Data_diff/P1000) · [上游训练配方](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/f85a15bfb09632c1699358f60fde584cc8795bbe/REPRODUCE.md)
