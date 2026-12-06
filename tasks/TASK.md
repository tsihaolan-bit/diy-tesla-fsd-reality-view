# F · 在 Windows RTX 5070 Ti 上做室内工厂环视重建成片

本次先做工厂。接到任务就在用户本机实际下载、建图、训练、渲染并推送。先回执本机 GPU 型号和任务 SHA。若同卡已有工作，等其释放显存再跑。原 KITTI 联调单保存在任务分支上一个版本，本轮优先工厂。只在 exec/diy-f-neural-graphics 交付，接续 0e61cac136ff41a8fd40fee0f758aa92f6241a66，任务长期基线 06aef9770cc106b33885f17afbbfb66363abfe7d。只增量使用 cfsd/neural-graphics/ 与 reports/DIY-F/round7/factory/，原始数据、依赖、权重、缓存放 F 的独立私有目录。不得改 Challenger 或共享环境，不向主线合并。

## 数据和取数入口

CMU TartanGround 的 AbandonedFactory2 / Data_diff / P1000 是室内工厂仿真差速地面机器人序列。每侧相机组有前、后、左、右、上、下六个 90° 方向，640×640，采集频率 10 Hz。作者的文件表列出这条轨迹的全部 12 路彩色与 12 路深度，以及位姿元数据、32 线模拟雷达和 IMU。27 个压缩包合计约 8.59 GB，不含权重和解压空间。沿用本机已有权重。数据源限这条轨迹：

- [数据目录](https://huggingface.co/datasets/theairlabcmu/TartanGround/tree/main/AbandonedFactory2/Data_diff/P1000)
- [作者逐包大小清单](https://github.com/castacks/tartanairpy/blob/158a6844d782942110967325ca3082f50ab2bfc7/tartanair/download_ground_files.txt#L1179)
- [传感器与官方下载器](https://tartanair.org/tartanground.html)

在 F 私有 Python 环境中，下面的命令只取上述文件。记录实际下载 revision、大小和耗时。HF 不通就用作者 download_ground 的 airlab 数据源。保留完整 RGB 分辨率，按官方格式解码米制深度和各方向光心位姿。

```python
from huggingface_hub import HfApi, snapshot_download
repo = "theairlabcmu/TartanGround"
rev = HfApi().dataset_info(repo).sha
folder = "AbandonedFactory2/Data_diff/P1000/"
parts = ["image_*.zip", "depth_*.zip", "lidar.zip", "imu.zip", "metadata.zip"]
print(rev)
snapshot_download(repo, repo_type="dataset", revision=rev,
                  allow_patterns=[folder + p for p in parts], local_dir="factory-private")
```

## 做出组会上能看的工厂画面

选一段有转向、近处设备或立柱、同时能看见左右墙面的连续轨迹。目标成片 12–20 秒，保留前后额外观测供离线重建。使用整套可用视向和位姿，把 RGB、深度和激光按采集时刻对齐，使用实测位姿序列时保留对应 IMU 元数据。只由沿途传感器生成地图，不把数据集整厂真值点云或游戏画面当成重建结果。输出注明仿真传感器、仿真真值深度及位姿。

复用上游 DIY 的 load_rig、原版融合、tools/train_gs.py --kind rig 和输出查看器。复用 F 已编译的 Vulkan/DLSS 程序；新增内容以数据适配为主。先从同一地图导出可播放原生基线。再按 [原作者 REPRODUCE.md 第 5 节](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/f85a15bfb09632c1699358f60fde584cc8795bbe/REPRODUCE.md) 的展示配方往上做，目标 30000 步、两轮带发布权重的 Difix，保留相机原图细节。遵循室内净空设置跟车距离、环绕半径与高度；画面要能看到车侧，避开穿墙镜头。作者使用 96 GB 卡，本机先读取显存并按实际能力分阶段加载；优先缩短重建空间窗口、裁取相关轨迹、分阶段出图，保留六向立体覆盖、原图与未裁掉的地图。训练显存或道路域 Difix 限制结果时，保留画质最好的本机完成版本和真实设置，无需等完整配方才交第一条片。若修复器凭空改写设备边缘或训练损失侧墙，主片选覆盖与细节更好的版本。

固定同一段时间线与虚拟镜头，交一条可直接播放的最佳版 MP4 和短对照（原生基线 vs 最佳版），以原生 1080p 输出为目标，标明真实内部渲染尺寸。包含同方向的源相机参考，清楚标注参考小窗。转弯前后让同一立柱、管线或设备边缘连续可见，观察其纹理能否保留、是否漂移或拖影。最后在同机位试已有 DLSS SR，优于原生时采用，否则交原生。避免靠锐化、放大、插帧或遮挡边缘来代替细节。报告首行放成片直链，给出传感器窗口、GPU、峰值显存、下载/建图/训练/渲染墙钟时间、实际训练步数、修复轮数和仍然模糊的具体时刻。交付后回传成果 SHA。

月面类比的备用数据是 [NASA POLAR Traverse View 1](https://ti.arc.nasa.gov/dataset/PolarTrav/downloads.html)，双目加标定、相机位置，单视向分包 3.2 GB。留作独立实拍类比实验；本次以工厂成片为完成条件。
