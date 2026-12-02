# 给 F 的 KITTI 0009 原版建图入口

在 Windows 5070 Ti 主机的独立 WSL2 Linux GPU 环境中运行。此处采用 WSL2 以保留作者训练输出依赖的 POSIX 符号链接；F 的原生 DLSS 渲染器可从 Windows 读取导出目录。D 已核对命令，硬件验证由 F 执行。请先交融合后的第一张可加载地图和同机位样图，再开训练。

## 输入与启动

读写分开：上游检出仅供读取，包、媒体、权重和产物放自己的磁盘。准备两个私有 Python 环境，PY 执行 Depth Pro 2 与融合，TPY 执行 Difix 和 gsplat。以下从 D 的成果仓库根目录运行。已有固定输入可直接设置 OBS；缺输入时执行下列 B 的 kitti_clip 命令。WORK、UP、B、OBS、PY、TPY 均用绝对路径。

```bash
set -euo pipefail
export D="$(pwd)/reports/DIY-D/round7/kitti0009/map.sh"
export WORK="$HOME/kitti0009/run01" UP="$HOME/kitti0009/upstream" B="$HOME/kitti0009/sensors"
mkdir -p "$WORK"
git clone https://github.com/faceninjahq/diy-tesla-fsd-reality-view "$UP"
git -C "$UP" checkout --detach f85a15bfb09632c1699358f60fde584cc8795bbe
git clone --single-branch -b exec/diy-b-sensors https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view "$B"
git -C "$B" checkout --detach 68b23f033cb7a7f611b20634dc1c7fb1477e5c50
export PY="$HOME/kitti0009/env-main/bin/python" TPY="$HOME/kitti0009/env-difix/bin/python"
export OBS="$WORK/kitti/observed"
# 仅当缺少原固定 observed 包时运行；B 会把留出集另存，不传给建图程序。
(cd "$WORK" && PYTHONPATH="$B" "$PY" -B -m cfsd.sensors.kitti_clip --output "$WORK/kitti")
bash "$D" prepare
bash "$D" fuse
bash "$D" serve
```

打开下方地址中的两台原版预设相机，均固定 2.0 秒、DPR 1、1280×720 视口。首图文件为 `$WORK/site/scenes/fused/static.spz`；请一起交整个场景目录、哈希、原版页面显示完成后的跟车/侧视截屏与实际训练状态。包含车辆和前视图的完整回放依赖 timeline、逐帧对象与媒体。`--static gs` 指定原版融合显示方式，此阶段训练步数为 **0**。

```text
http://127.0.0.1:8797/viewer3d.html?d=scenes/fused&t=2&view=tesla&play=0&lite=0&dpr=1
http://127.0.0.1:8797/viewer3d.html?d=scenes/fused&t=2&view=side&play=0&lite=0&dpr=1
```

## 训练、车辆处理与同图对照

在第二个终端沿用相同变量。准备研究用途官方发布包中的 difix_ft.pt（作者列为 1.7 GB），按发布方清单验证包，记录来源和哈希；设置 NVIDIA 官方 Difix3D 的 src 路径以便导入 pipeline_difix。预训练基础模型还需 nvidia/difix_ref 和 nvidia/segformer-b3-finetuned-ade-512-512。主环境需匹配目标卡的 CUDA Torch、Apple ml-depth-pro-2 和 apple/DepthPro2-L、apple/DepthPro2-focal、ultralytics/YOLO11x-seg、nvdiffrast、gsplat，以及 numpy、Pillow、OpenCV 等原版依赖。扩展与驱动按实际 GPU 验证；作者的 pod_setup.sh 以专用容器为目标。[作者依赖与许可](https://github.com/faceninjahq/diy-tesla-fsd-reality-view/blob/f85a15bfb09632c1699358f60fde584cc8795bbe/REPRODUCE.md)

```bash
export DIFIX="$HOME/kitti0009/release/weights/difix_ft.pt"
export PYTHONPATH="$HOME/kitti0009/Difix3D/src${PYTHONPATH:+:$PYTHONPATH}"
bash "$D" train
bash "$D" finish
```

训练完成后同两条 URL 改用 `d=scenes/trained`。原版跟踪、原生整数像素中心 Rig 的照片核验和 clean_rest 后输出 `$WORK/site/scenes/trained/`。对于 KITTI 不使用 Pittsburgh 专属 labels。训练证据应包括 train_gs.json 的实际步数/轮数/点数、两轮 pseudo 日志及载入 fine-tuned UNet 的日志。手工框仅供既有回归。若训练因 OOM 或缺权重中止，保留融合图与错误，训练状态标作中断。

交给 E/F 原生显示时使用同一份 `trained-scene.sha256` 固定整个场景，包括 tracks、逐帧对象和时间线。先核对原生后端与原版同机位，再固定轨迹、动态层、输出分辨率，比较原生分辨率、低分辨率普通放大，以及相同内外分辨率的 DLSS SR Quality。分别记录场景生成用时、显存峰值和渲染 GPU 帧时间。E/F 应保留颜色、深度、运动矢量、抖动、历史重置以及本场景实际 SDK 调用证据。

## 输入与验收依据

Task 指定的 B 首交 `51d306c9edbbcd811ca4d123d21ba2d20f81d299` 标定了固定的 41 张 CAM02 建图曝光。使用 B 后续已发布的 `68b23f033cb7a7f611b20634dc1c7fb1477e5c50` 区分建图整数中心和 gsplat 半整数中心，原始曝光、时间和 OXTS 位姿相同。prepare 校验两个索引和逐文件 SHA-256；CAM03 和 10 张时间留出均不入图。原始片段来自 KITTI Raw 2011_09_26_drive_0009_sync，KITTI CC BY-NC-SA 3.0。[B 的首次交接](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/51d306c9edbbcd811ca4d123d21ba2d20f81d299/reports/DIY-B/round7/HANDOFF.md) · [B 的像素中心与命令](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/68b23f033cb7a7f611b20634dc1c7fb1477e5c50/reports/DIY-B/round7/RESULT.md)

fuse 每次新建质量缓存，避免误读历史 Velodyne 缓存。请检查 fusion.log 的模型/掩码加载与耗时、front.json 的模型/设备/41 帧、front.mask.npy 的逐帧非零像素、融合包 static.npz 点数、41 个时间点中各自的对象文件及有效点数。零对象帧按实登记。重试部分失败的融合或训练时保留失败目录，先改名或在新的 WORK 中复跑。实际 VRAM、磁盘峰值以本机记录为准；可另开终端运行 `nvidia-smi --query-gpu=timestamp,name,memory.used,memory.total --format=csv -l 1`，用 `du -sh "$WORK"` 记录阶段磁盘占用。

## 可立即复跑的 CPU 对照样图

用上文 prepare 生成的 integer Rig，在新的私有输出路径运行以下独立对照。两张样图用作者未修改的 viewer3d.html 和原版依赖加载，固定 2 秒跟车/侧视。授权来源为 KITTI Raw 与作者项目；KITTI 数据及派生图按 CC BY-NC-SA 3.0 使用。原版 HUD 会按传入的 model 参数拼接 Depth Pro 名称；本组这两张样图实际读的是 Velodyne 测量缓存。

```bash
cd "$WORK"
PYTHONPATH="$UP:$B" "$PY" -B -m cfsd.sensors.kitti_run_cache --observed "$OBS" --rig "$WORK/integer" --output "$WORK/measured-cache"
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 "$PY" -B "$UP/run.py" rig --rig "$WORK/integer" --out diag-run --bundle diag-bundle \
  --cache measured-cache --device cpu --fuse-device cpu --model S --depth-w 1242 --live none --static points --render points \
  --memory fuse --W 640 --H 360 --insets 0 --interp 1 --label 'KITTI CAM02 measured Velodyne cache'
"$PY" -B "$UP/tools/export_web3d.py" diag-bundle diag-web --max-static 48000
mkdir -p smoke-site/scenes
cp "$UP/viewer/viewer3d.html" smoke-site/
ln -s "$UP/assets" smoke-site/assets
ln -s "$WORK/diag-web" smoke-site/scenes/velodyne
"$PY" -m http.server 17867 --bind 127.0.0.1 --directory smoke-site
```

D 实际文件位于私有目录 `/tmp/d76/work/diag-web/static.spz`。本地入口为 `http://127.0.0.1:17867/viewer3d.html?d=scenes/velodyne&t=2&view=tesla&play=0&lite=0&dpr=1`，侧视改 `view=side`。两机位导出的训练状态均为 0 步，动态对象文件为 0；它们用于验证数据、导出和加载。质量路径的 map.sh 会另外保存 quality-evidence.json，逐帧记录有效深度、动态掩码像素和实际对象点数。[跟车样图](velodyne-tesla.jpg) · [侧视样图](velodyne-side.jpg) · [实测哈希](cpu-evidence.json)
