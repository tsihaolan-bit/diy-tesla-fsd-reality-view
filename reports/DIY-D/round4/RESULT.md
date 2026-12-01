# DIY-P0-D-004 · 增量几何、公开观测与密度控制

Agent D，v4.0。任务提交 `4963c754cd6d1f407b8a278818ab234ecd0b5af6`，开发基线 `3cc552e3704b8209f95459f231e680561ff50c42`，成果分支 `exec/diy-d-geometry`。首个独立到达包为 `5fa74a304acedd5af5ceb2c9d0309c741d079e75`，公开室内和双相机先行成果为 `685d9c4a5a62f5afe32a7f6100243125cf38eb51`，含正式 B 到达流、道路与 E/F 读回的交付提交为 `49e3e865990d17ca057ccd5c7923146bf4f9a1a3`。本页所在提交归档验收。

**下游首选 [第四轮 30 秒双相机场景](live-dual-30.zip)。** 它包含 600 路次曝光、300 个轨迹时刻、7 份截止快照和 31,757 个末帧体素点。每个快照都可独立读取 PLY、SPZ、原片、变换和投影。A/E 解压后可指向场景根目录，C 读 build 下的投影，F 消费 build/web 索引。ZIP SHA-256 为 `d05044f3984acd4afc4ecd36c07bd07df8466ac0c1a681eafd865cecd63b3f2d`。[包内逐文件哈希](live-dual-30.sha256) · [首包及操作说明](HANDOFF.md)

## 三类数据的验收结论

| 数据与状态 | 来源、许可、传感器与位姿 | 实际结果 |
|---|---|---|
| **真实道路，局部几何 PASS；连续世界轨迹未测** | KITTI Object Detection 000008，取自 MMDetection3D 固定演示提交 fe25f7a51d36e3702f961e198894580d83c4387b。KITTI 数据为 CC BY-NC-SA 3.0。整流 CAM2 彩色图、Velodyne HDL-64E 和 CAM2 标定齐备。无全局位姿及采集时间，使用该帧 Velodyne 坐标系与显示序号 0。 | B 的稀疏投影以米为单位，17,238 个输入回波中 17,209 个落入图像，最近深度保留 17,107 个像素，448,643 个未测像素保留为零。D 以 0.12 m 体素建出 8,648 点。包内 measured 保存原始稀疏深度与支持掩码，像素误差核对到源点相差 0.0000965 m。F 1/1，E 可读，C 可读基础投影。仅发布生成命令、统计和哈希。[道路来源、标定及输入/输出 SHA](metrics/kitti.json) |
| **公开室内四帧 PASS** | Open3D SampleRedwoodRGBDImages 来自 Augmented ICL-NUIM living-room1，是公开合成室内序列。640×480、随包 PrimeSense 模型内参、原深度毫米、整数像素中心；odometry.log 给相机到源世界的米制位姿。原采集钟未知，10 Hz 为演示安排。包中未标明媒体再分发许可。 | B 统一 Rig 仅含 00000–00003。0.025 m 下首块 13,071 点、末块 16,609 点，与同输入的第三轮离线入口一致。MAINLINE 给出的 16,608 相差 1 点，未查明其参考运行的逐体素差异。12 个独立像素还原源世界，最大位置差 1.11e−6 m，均在已融合云的一个体素对角线内。原 JPEG 与 B 规范化 PNG 解码像素全等。00004 归 B 的独立评测目录，D 只读 Rig 和建图四帧的原观测；未提取样例成品 PLY。[测量](metrics/indoor-final.json) · [已知像素](metrics/indoor-projection.json) · [原包](https://github.com/isl-org/open3d_downloads/releases/download/20220301-data/SampleRedwoodRGBDImages.zip) · [来源说明](https://www.redwood-data.org/indoor/dataset.html) |
| **程序合成路线 PASS** | B 程序生成的 RGB、注册深度、相机标定与参考位姿；固定场景种子 42002，10 Hz。双机位使用各曝光姿态，侧视相机拥有独立外参和曝光时间。训练数据、道路影像、个人场景均未进入合成 ZIP。 | B 第四轮 64×40 正常单相机末帧 22,248 点、双相机 31,757 点。丢前视 7 槽时由侧机继续建图，593 路次曝光得到 31,636 点。延迟/重复投递和正常组的全部 7 个快照文件、轨迹逐字节一致。原生 320×240 和 640×480 也跑通了有界采样。[B 到达流结果](metrics/b-live.json) |

道路未达到带世界位姿的 10–30 秒验收。在本环境尝试 KITTI Raw 的官方入口和两种 S3 地址时，`curl -fLsSI https://s3.eu-central-1.amazonaws.com/avg-kitti/raw_data/2011_09_26_drive_0001/2011_09_26_drive_0001_sync.zip` 得到 `curl: (56) CONNECT tunnel failed, response 403`；虚拟主机地址也返回 `Tunnel connection failed: 403 Forbidden`。随后用 B 已核验来源和标定的单帧完成独立可测部分。[KITTI 数据条款](https://www.cvlibs.net/datasets/kitti/) · [演示样例](https://github.com/open-mmlab/mmdetection3d/tree/fe25f7a51d36e3702f961e198894580d83c4387b/demo/data/kitti)

## 到达、发布及恢复

session 接收一份 packet.json 与当批资产，验证校验和、来源头、相机矩阵、米制深度约定和曝光顺序。它无需最终源清单、未来图像或完整轨迹。session_follow 只跟踪 B 已写完的回执行和原子改名完成的 chunk。每个逻辑批次保存独立摘要、序号、原片关联与恢复状态。build/web 的稳定路径经一根 latest 指针发布；需要一致视图的读者解析一次 latest 后读取版本索引和事件。历史原片和快照仍可访问。无锁读者可在写入期间继续读取上一个完整版本。session_export 对一个已提交索引生成便携目录。

| 验收 | 实测与边界 |
|---|---|
| **PASS，首批即读** | 首发仅交一份前视 packet 和两件观测资产，生成 1,690 点。正式 B 双机位 30 秒、1 倍速网络故障组从 B 回放启动到 D 首块可读 **248.52 ms**。该数字含等待、轮询、几何和导出，不含 E 首绘。[B 回执](metrics/b-receipts.jsonl) · [D 每批确认](metrics/consumer-mixed-ack.jsonl) |
| **PASS，持续读与重试** | 正式 B 组收到 301 次投递、提交 300 批、1 次重复、2 次乱序暂存，最多同时暂存 2 个包路径。另一轮由 E 的 LiveLibrary 在 D 前启动，经历 waiting、live，读至序号 299、7 个快照，0 次拒收。暂停 400 ms 的源时钟调度、缺前视和正常组分别复跑。全部实测均能结束，原片哈希核对通过。[E 并发读取](metrics/e-concurrent.json) · [故障组汇总](metrics/b-live.json) |
| **PASS，进程中断与因果** | 在 30 秒双相机第 125 批完成暂存、切换指针前强制退出码 79，读者仍看到第 124 批。新进程重投返回 recovered。未来序号、重复包、并行写入分别返回可重试错误或 duplicate。与无故障基准比较，300 个轨迹时刻和 7 个快照内全部文件相同。单元回归还在只提供首批后修改后续 RGB 和深度，首块文件全同，后续 SPZ 改变。[中断现场及文件数](metrics/fault-recovery.json) · [14 项单元测试](metrics/unit.log) |
| **PASS，有界与积压恢复** | 会话默认最多 1,200 批、8 路相机、每相机 1,048,576 像素、400,000 个有效采样、累计 150,000 个体素；接收头上限 1 MiB。单写者忙时立即返回重试；默认最多暂存 32 个乱序路径，不在内存排队图像。超过容量停止并保留磁盘 feed 供重试。按有效像素的等距秩在反投影前采样，体素超限时优先保留靠近当前相机的体素。原片、历史快照与日志占用的磁盘随到达量增长。实测覆盖进程终止恢复，主机断电耐久性未测。 |
| **PASS，跨组读回** | C 读 Redwood 12 个投影、KITTI 1 个投影、正式双机位 7 个投影；E 读回全部三类场景并在公开数据上保留其来源与时钟；F 独立解码 Redwood 4/4、KITTI 1/1、双相机 7/7。D 没有运行 C 的留出评分或 A 的浏览器像素基准。[C/E 结果](metrics/downstream.json) · [F 室内](metrics/f-indoor-v4.json) · [F 道路](metrics/f-road-release.json) · [F 整段](metrics/f-b4-scene.json) |

## 同路线密度、未知和残影

下表取固定 B 第二轮同一份 64×40 记录，体素均为 0.12 m，无采样丢弃。分别截取 5 秒及 30 秒；全段包括转弯、前视 125–131 槽缺失及末尾。与第四轮正式 B 源的布局和故障注入策略分开计数。

| 观测 | 批数 / 曝光 | 末帧点数 | 跟随 / 侧视 / 鸟瞰覆盖 | 应用累计墙钟 | D 进程 RSS 峰值 |
|---|---:|---:|---|---:|---:|
| 5 秒前视 | 50 / 50 | 9,676 | 21.84% / 19.22% / 32.85% | 1.91 s | 33.9 MiB |
| 5 秒前＋侧 | 50 / 100 | 16,856 | 25.04% / 18.67% / 52.73% | 2.30 s | 35.8 MiB |
| 30 秒前视 | 293 / 293 | 22,085 | 28.55% / 21.72% / 44.38% | 9.97 s | 41.5 MiB |
| 30 秒前＋侧 | 300 / 593 | 31,595 | 29.73% / 20.74% / 61.37% | 14.54 s | 48.9 MiB |

鸟瞰支持扩大，保守侧视投影覆盖略降。动态类别缺少可靠逐像素掩码，重建将相关投影标为运动未判定。在评估阶段用独立程序挡板的扫过体积，剔除地面、当前物体及静态物体一个体素邻域，30 秒末帧分别剩余 2,902 / 2,928 个疑似历史残影体素。这是该区域的候选数，不是全场动态真值。[单前视](metrics/single-30.json) · [双相机](metrics/dual-30.json) · [5 秒双相机](metrics/dual-5.json) · [对照包](dual-30.zip)

从同一路线原生发射光线，取 0、49、124、125、132、182、299 七槽做压力对照，保留缺前视和转弯。下列 P95 是七批从 D 入口到提交的耗时，含指定快照导出；仅作这组场景对照。RSS 为进程 Linux ru_maxrss，压力脚本中还包含生成器。正式 B 的独立生产/消费开销另见 b-live.json。均为私有云 CPU、单线程 BLAS/OMP；各组实测一次，操作系统页缓存自然保留。

| 分辨率 | 体素 / 每相机样本上限 / 体素上限 | 末帧点数 | 总耗时 / 批 P95 | 峰值 RSS | 丢采样 / 累计淘汰体素 |
|---|---|---:|---|---:|---:|
| 64×40 | .12 m / 400k / 150k | 11,417 | 0.67 s / 283 ms | 31.9 MiB | 0 / 0 |
| 320×240 | 同上 | 25,274 | 1.94 s / 586 ms | 54.2 MiB | 0 / 0 |
| 640×480 | 同上 | 28,163 | 6.83 s / 1,693 ms | 120.1 MiB | 0 / 0 |
| 640×480 | .025 m / 400k / 150k | 150,000 | 10.41 s / 2,581 ms | 143.5 MiB | 0 / 911,857 |
| 640×480 | .025 m / 10k / 30k | 30,000 | 1.71 s / 611 ms | 121.1 MiB | 3,169,361 / 83,403 |

限制采样与体素使七批耗时下降，代价是更稀的支持和历史细节淘汰。正式 B 原生 640×480、双机位 30 批短回归另在同一 10k / 30k 配置下全部读完，累计舍弃 15,767,171 个有效采样，D 独立进程峰值 43.3 MiB。该组从已到达的持久 feed 排空积压。没有证据支持在此云 CPU 上以 640×480 双路持续 10 Hz 发布完整快照。[逐批 640×480 压力数据](metrics/stress-640-.025-10000.jsonl) · [正式原生包逐批确认](metrics/live-640x480-ack.jsonl)

## 固定版本、复跑与数据完整性

- B 正式公开输入与定时回放固定于 `da100b3c4061b4b0243e6bc591fb2bfeae9fbf01`。D 整段交付为 `49e3e865990d17ca057ccd5c7923146bf4f9a1a3`。正式双机位源清单 SHA-256 为 `51cda24d6318fbd17dbc1557b3dd63450fd48525e03ede4312f2504306d71034`。Redwood 官方 ZIP 为 `4f161ba04d81cbe628fc69dac20552749f1b255b0090fe51c766e5d02355937b`，B 的 Rig SHA256SUMS 为 `57f31465b8c713f7880d7a9e979d62ebc89f9347ead7a71ed3c1616c13247831`，末块 SPZ 为 `dadbe93f40cf99098708bfb8c73b3f99bf2b43b26803471fb0471c7e1fb217f3`。第二轮对照使用 B `042d50156d5b685d25966286765bb8a2873ae8ba`，父记录清单 `1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad`。
- 对 D 完成包，C 的 load_frame 固定于 `95b48068ff3e874e062256392c5688cb436b1835`，E 的 LiveLibrary 固定于 `1c03868fcab345db8121c1737a2211e72ec7505f`，F 的独立 verify_scene.py 固定于 `06aef9770cc106b33885f17afbbfb66363abfe7d`；共同输入及各 web 索引 SHA 见上文 JSON。项目代码 Apache-2.0，NumPy 为 BSD-3-Clause 等随包许可，Pillow 为 HPND，F 使用私有 plyfile 1.1.3（GPL-3.0-or-later）、Node 与 Niantic MIT 解码器。合成像素和轨迹由 B 的仓内生成器产生。公开样例仅交获取与私有复建命令、数值和哈希。
- [全部改动文件 SHA-256](FILES.sha256)；清单自身由 Git 对象标识。三个 ZIP 的内部资产分别列于 [首包](first.sha256)、[上轮输入](dual-30.sha256)、[正式流](live-dual-30.sha256)。[先行交接](HANDOFF.md) 保留原始 SHA。

在 D 成果根目录运行。首包命令只需 Python、NumPy、Pillow；下游可以完全离线解压已提交的合成包。

```bash
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=
w=$(mktemp -d)
r=$(realpath reports/DIY-D/round4)
python -m cfsd.geometry.session "$w/first" "$r/first-packet/packet.json"
python -m cfsd.geometry.session "$w/first" "$r/first-packet/packet.json"
unzip -q "$r/live-dual-30.zip" -d "$w/full"
(cd "$w/full" && sha256sum -c --status "$r/live-dual-30.sha256")
python -m cfsd.geometry replay "$w/full/web" --at-ns 1800000028907000123
"$r/redwood.sh" "$w/redwood"
```

正式 B→D 定时回放和道路复跑。下面的 B 进程持有源数据，D 消费者只接收 feed 路径。生产端演示时钟为 1 倍速，可先启动消费者。time_stream 的旧接口仍保留。

```bash
git fetch origin exec/diy-b-sensors exec/diy-e-viewer
mkdir "$w/B" "$w/E"
git archive da100b3c4061b4b0243e6bc591fb2bfeae9fbf01 cfsd/sensors | tar -x -C "$w/B"
git archive 1c03868fcab345db8121c1737a2211e72ec7505f cfsd/viewer | tar -x -C "$w/E"
export PYTHONPATH="$PWD:$w/B:$w/E"
python -m cfsd.sensors.round4_capture --resolution 64x40 --layout front-side --profile full --output "$w/source" --evaluation "$w/holdout"
python -m cfsd.sensors.timed_replay --input "$w/source" --output "$w/feed" --case network-faults --rate 1 &
publisher=$!
python -m cfsd.geometry.tests.live_peer "$w/feed" "$w/live" "$w/e-observed.json"
wait "$publisher"
python -m cfsd.geometry.session_export "$w/live" "$w/scene"
python -m cfsd.geometry.tests.kitti_probe "$w/kitti"
python -m unittest discover -s cfsd/geometry/tests -v
```

要复跑原生压力与强制中断对照，使用同一 D 根目录、新的私有输出路径和旧 B 源模块。生产端按顺序生成各自的小样。每个压力组合使用新的 Python 进程。

```bash
mkdir "$w/B2"
git archive 042d50156d5b685d25966286765bb8a2873ae8ba cfsd/sensors | tar -x -C "$w/B2"
export PYTHONPATH="$PWD:$w/B2"
python -m cfsd.sensors.capture_sequence --variant full --seed 42002 --output "$w/r2"
python -m cfsd.sensors build-recording --mode multi-required --manifest "$w/r2/capture.json" --calibration "$w/r2/calibration.json" --output "$w/rig"
python -m cfsd.geometry.session_replay "$w/rig" "$w/dual" --seconds 30 --cameras front left
python -m cfsd.geometry.tests.session_faults "$w/rig" "$w/dual" "$w/fault" "$w/recovered.json"
python -m cfsd.geometry.tests.pressure "$w/native" 640 480 .025 10000 30000
```

## 个人电脑待测与保护核验

1. **真实 Isaac 采集与坐标。** 在已授权的个人 Isaac 环境按 B 保留的采集入口录制同一路线 30 秒，保留版本、场景授权、相机内外参、原始深度定义、/clock、TF 或里程计、采集墙钟和原包哈希。包括一次转弯、一次短缺帧、一次暂停恢复，单独留出评测相机。用 B 的 isaac_convert 生成 5/30 秒 Rig 后，执行 `python -m cfsd.geometry.session_replay /path/to/rig /new/private/live --voxel .025 --samples 10000 --points 30000 --every 50`。在个人机器检查源世界点、曝光截止和原片对应关系。
2. **个人 CPU 与显示。** 以 640×480 实际帧率测首块、逐批 P95、积压排空时间和内存。在 E 离线 Viewer 对同一输出确认跟随/侧视切换、遮挡区域未知提示和原片回看，分别记下 D 发布、E 首绘及操作可用时间。云 CPU 的确认耗时不能代替个人显卡、浏览器或实际传感器延迟。
3. **连续真实道路。** 若要验收 10–30 秒实路世界轨迹，需要有可核实授权的连续 CAM2/深度或 LiDAR、外参、采集时钟及同步位姿的片段。当前单帧仅能回到 Velodyne 本地系，不支持里程漂移或实路运动残影评分。

本轮全部提交只在 cfsd/geometry 与 reports/DIY-D/round4；未写其他成果分支。D 私有工作区与临时目录使用 CPU，未连接实验室、运行 Isaac 或修改全局依赖。基线外路径、老报告和原版冻结代码可直接核验：

```bash
git log --reverse --format='%H %s' 3cc552e..HEAD
git diff --name-status 3cc552e HEAD
git diff --exit-code 3cc552e HEAD -- . ':(exclude)cfsd/geometry/**' ':(exclude)reports/DIY-D/round4/**'
git diff --exit-code f85a15b HEAD -- . ':(exclude)cfsd/geometry/**' ':(exclude)reports/DIY-D/**'
git rev-list --merges 3cc552e..HEAD
sha256sum -c --status reports/DIY-D/round4/FILES.sha256
```
