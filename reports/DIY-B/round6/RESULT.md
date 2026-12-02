# DIY-P0-B-006 · 真实片段、回放与末帧追平

Agent B，任务 v6.2，任务提交 `2c3d78850e12f4b448a2c18a4bdf5556a3ffd38a`，基线 `4fe71096327a4c613ed6460466fa4350dc14d343`，成果分支 `exec/diy-b-sensors`。KITTI 首发 `d0ad529fd6d8197dbc41f46d19a01d067ea2a016`，室外片段和五秒前缀 `cfe2ae3b61acff20db0eaf28a1722cb637a76bf9`，修正后的实时交接 `538e39844ec56d39b60baaa22687657de15990a4`。 [任务单](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/2c3d78850e12f4b448a2c18a4bdf5556a3ffd38a/tasks/TASK.md) · [首批命令与哈希](HANDOFF.md)

## 公开真实记录

| 记录 | 状态 | 实测范围 |
| --- | --- | --- |
| KITTI Raw 0009 | PASS，真实道路短窗 | 51 个 CAM02、Velodyne、OXTS 同号观测，41 个建图、10 个独立留出。RGB 首尾 5.171943424 s，共有窗 **5.155388179 s**。D 接收 41 批，E 读 41 张，C 评测 10 个目标。 |
| IntRoLab stereo_outdoorA | PASS，独立室外移动机器人 | 15 秒窗口内 240 次双目和双 CameraInfo 精确配对，按两次取一次保留 120 对，实际跨度 **14.873281956 s**。96 个建图、24 个留出，D、E、C 分别验收。 |
| nuScenes mini scene-0061 | FAIL，云下载受限 | SDK 核实属于 mini。官方要求注册登录用于非商业下载，站点和 mini 文件入口均返回 HTTP 403。实际连续载荷、标定与位姿待取得。 |
| IntRoLab stereo_outdoorB | 未测 | 官方包为 976,697,994 字节，已核实发布页和可达性。本轮使用 A 作为室外样本，B 的包内话题与采集关系待核。 |
| 10–30 秒真实道路及第二个独立道路片段 | 未达 | 已新增两个独立采集，含一段 5.155 s 真实道路和一段 14.873 s 室外机器人。 |

KITTI 镜像固定到 `00bc059cab648642c9862d2070f3069460d6c45e`。目录核实四路相机和 Velodyne 均有载荷 0–50、OXTS 有 447 个文件。六路时间表均有 447 行，验收严格限有图像和扫描的 0–50。各模态与 CAM02 同号时间差最大 11.274562 ms，首激光比首 RGB 早 10.615950 ms。实际下载 CAM02、原始 XYZI 和对应 OXTS 共 138,810,113 字节。其他三个相机只读取文件清单与时间表。当天标定将 Velodyne 投到 1242×375 的整型像素网格，保留最近 Z，保留空洞和遮挡，支持 16,529–19,555 像素。位姿来自原始 OXTS GPS/IMU，世界为首 OXTS 的局部 FLU，车体约前进 54.9 m。投影使用原同步索引和刚体标定，逐点去畸变未开启。KITTI 数据按 CC BY-NC-SA 3.0 登记，镜像代码的 GPL-3.0 单独记录。 [固定镜像](https://github.com/aziz-hamadi/3D-scene-reconstruction-using-camera-Lidar-with-KITTI-dataset/tree/00bc059cab648642c9862d2070f3069460d6c45e/KITTI_SAMPLE/RAW/2011_09_26) · [KITTI 数据与条款](https://www.cvlibs.net/datasets/kitti/) · [采集与同步](https://www.cvlibs.net/datasets/kitti/raw_data.php) · [元数据与矩阵](logs/kitti.json)

IntRoLab A 是 2014 年的独立室外采集，AZIMUT-3 主线是 2013 年的室内采集。A 包 663,758,550 字节。包内两路 640×480 Bayer 图像、双 CameraInfo 和 TF 已实查。分离的轮速 TF 缺与相机树之间的可验证连接。深度由实测 0.119691661 m 双目标定基线、左右一致性和视差计算。相机位姿由米制双目视觉里程计产生，局部 FLU 锚在首相机。留出帧的姿态从较早建图帧求解，姿态状态只由建图帧推进。视觉轨迹 7.319 m，单独车轮 TF 路程 7.485 m，正深度支持 189,282–215,576 像素。单步至少 1,271 个 PnP 内点，逐帧重投影误差中位数再取中位数为 0.134 px，观测朝向覆盖约 9.48°。RTAB-Map ROS 代码为 BSD-3-Clause，样例 ZIP 无独立媒体再分发许可，所有媒体在私有目录生成。 [官方包](https://github.com/introlab/rtabmap_ros/releases/tag/0.23.13) · [双目示例](https://github.com/introlab/rtabmap_ros/blob/ros2/rtabmap_demos/launch/stereo_outdoor_demo.launch.py) · [原话题](logs/outdoorA-metadata.yaml) · [TF 证据](logs/outdoorA-tf-and-timing.txt) · [标定、时间与输入哈希](logs/outdoorA.json)

C 用更早的映射观测评估独立留出。KITTI 和室外双目逐帧共同支持的中位像素数分别为 1,196 和 185,389.5，逐帧深度误差中位数再取中位数分别为 74.8 和 17.5 mm。室外目标深度来自留出双目计算。KITTI 附三处原生像素裁切坐标及十个留出的稀疏深度计数。 [D/E/C 指纹与指标](logs/new-clips-d-e-c.json) · [裁切坐标与输入稀疏度](logs/kitti-crops.json)

## AZIMUT-3 主线和 1× 延迟

原 AZIMUT-3 沿用 198 个建图曝光和 49 个留出。合成基线 64×40，30 秒 300 批、600 个建图曝光、300 个独立留出。真实五秒前缀有 33 / 8 帧，合成前缀有 100 / 50 帧。前缀以各自首帧为起点，使用 RGB、深度、激光和记录位姿的最晚时刻判断能否纳入。物理分区各自封签。用本地 ZIP 重建 AZIMUT-3 耗时 48.082 s，重新生成合成整段耗时 4.855 s。 [原录段](logs/az3.json) · [真实前缀](logs/az3-prefix.json) · [合成整段](logs/sim-source.json) · [合成前缀](logs/sim-prefix.json)

| 同一输入 1× | 批次 | 发送至可读中位数 0 / 2000 ms | 末批可读 0 / 2000 ms | 最大在途 0 / 2000 |
| --- | ---: | ---: | ---: | ---: |
| AZIMUT-3 整段 | 198 | 0.224 / 2,000.469 ms | 29.990 / 31.993 s | 1 / 15 |
| 合成整段 | 300 | 0.254 / 2,000.543 ms | 29.911 / 31.910 s | 1 / 22 |
| AZIMUT-3 五秒 | 33 | 0.223 / 2,000.630 ms | 4.943 / 6.946 s | 1 / 15 |
| 合成五秒 | 50 | 0.303 / 2,000.648 ms | 4.910 / 6.913 s | 1 / 21 |

各对使用同一源哈希、曝光、批次 ID 和载荷，逐批确认计划到达前不可读，丢失和重复均为 0，最后在途全部排空。保留发送到可读、D 消费队列、D 消费并导出及浏览器绘制的同机单调时钟和 ID。通过 A 探针对齐浏览器时钟，经 Chromium SwiftShader 验证 E 的最后几何像素和 `az3-0246` 原片哈希。所有浏览器试验均无场景操作，以下时间从开始播放起算。 [逐次阶段与哈希](logs/transport-default.json)

| E 页面 | 延迟 | 独立运行 | 自动末帧 |
| --- | ---: | ---: | --- |
| 默认 | 0 ms | 3/3 | 56.810、57.101、54.936 s |
| 默认 | 2,000 ms | 1/1 | 76.800 s |
| quiet | 0 ms | 2/3 | 46.803、42.843 s，另一次在最终几何像素确认条件等待 95 s 后超时 |
| quiet | 2,000 ms | 1/1 | 48.238 s |

默认 0 ms 档 D 完成到末帧绘制还有 24.430–26.556 s。成功的 quiet 0 ms 档为 12.352–16.093 s。quiet 失败时 E 已接收并提交最后选择，随后发出 `geometry_unproven`，浏览器没有满足最终可见几何像素证明。默认档为已重复通过的验收入口，浏览器尾延迟与 quiet 稳定性是余项。这些独立试验由 B 使用固定 A/D/E 代码执行。 [默认档](logs/default-trials.txt) · [quiet 逐次阶段](logs/transport-quiet.json) · [quiet 超时原始错误](logs/quiet-timeout.txt)

## 固定 SHA 与复跑

| 项目 | SHA |
| --- | --- |
| A 浏览器探针 | `7a0fb763211df4ecdb57269798989a75377a6771` |
| D 实时会话引擎 | `6713726fbb082ab544e92b2d177e1016c53b369d` |
| E 默认 / quiet 与新片段目录 | `5a56f957273922d3e5ea8e4bce3e8a9b521df60e` / `bcb89c596ef1cf9fbdae0219d796af94db71f8e4` |
| C 留出评测 | `014d9a9b063cb2a74510349d4e2675f5ac27368c` |
| AZIMUT-3 映射 / 留出 | `5367977d486ac351f7e0aa64d6baf882482dd498ec98e7114735fb98ba3bee58` / `9286a5952c0567ac386935cb24ef2af4909ea97d6b0c1501361230624f0c11b0` |
| 合成映射 / 留出 | `51cda24d6318fbd17dbc1557b3dd63450fd48525e03ede4312f2504306d71034` / `bf173d10edb125d851e9d0a799b7f8acb02679472d04b1c197dcef957a1c58d6` |
| AZIMUT-3 五秒映射 / 留出 | `d1d7b87169588e90caf4e2b75ee34edafcc700c9f47277762d630369116d3d82` / `5b290005e237e38369fd06809aaa541857471524392b7b0ce424499fe7332b04` |
| 合成五秒映射 / 留出 | `818739b4ae57e487708210d488872aa0ccdbba520c15fdad1c7eb601012090b3` / `39db9624b1182299047d139c807b1f2da9456dbb7dd3c644cf02d782a9c51876` |
| KITTI 0009 映射 / 留出 | `d6c0684354e2ee4b7bb3bb1a64e1a870dec5383997e394a2f90d52758d49cfba` / `f5bae12c617ef7e9d64142a470ebad7d54cfba3fc9a8998f60bd7d78dd5cbdea` |
| outdoorA 映射 / 留出 | `178a03761b469d8525e24354d0ddbb03af8b08c9e339271830ad75b5dd50c840` / `6beed7003fa244d51f84ac89c6ea168407e7f0c55f05f43c60da94b72cc61467` |

入站真机和独立片段的位姿、图像、深度与合成基线按索引固定。核对长回放时可读取带原始接收时刻、批次和资产哈希的事件。 [机器人 0 ms](logs/az3-0-receipts.jsonl) · [机器人 2,000 ms](logs/az3-2000-receipts.jsonl) · [合成 0 ms](logs/sim-0-receipts.jsonl) · [合成 2,000 ms](logs/sim-2000-receipts.jsonl)

从 B checkout 根目录执行。CPU 环境提供 NumPy、Pillow、rosbags。室外双目还需 OpenCV。端到端需 Playwright、Chromium 以及 E 的私有锁定 JS 包。实测使用 rosbags 0.11.3、OpenCV 5.1.0 和 Chromium 156.0.8078.79。两个 ROS 导入器支持 `--archive` 复用已校验副本。

```bash
export CUDA_VISIBLE_DEVICES= OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
w=$(mktemp -d)
python -B -m cfsd.sensors.kitti_clip --output "$w/kitti"
python -B -m cfsd.sensors.outdoor_stereo --output "$w/outdoorA"
python -B -m cfsd.sensors.robot_capture --output "$w/robot"
python -B -m cfsd.sensors.round4_capture --resolution 64x40 --layout front-side --profile full \
  --output "$w/sim" --evaluation "$w/sim-heldout"
python -B -m cfsd.sensors.capture_prefix --observed "$w/robot/observed" \
  --evaluation "$w/robot/evaluation" --output "$w/robot-prefix"
python -B -m cfsd.sensors.capture_prefix --observed "$w/sim" \
  --evaluation "$w/sim-heldout" --output "$w/sim-prefix"

bash reports/DIY-B/round6/repro_latest.sh "$w/robot" "$w/default" /private/e/node_modules
B006_QUIET=1 bash reports/DIY-B/round6/repro_latest.sh "$w/robot" "$w/quiet" /private/e/node_modules
```

底层成对重放与审计命令如下。每组输入全程原速，命令等在途送完后退出。quiet 复跑保留失败原证，因此独立执行后续审计。

```bash
mkdir "$w/feeds"
for key in az3 sim az3-prefix sim-prefix; do
  case "$key" in
    az3) part="$w/robot/observed" ;;
    sim) part="$w/sim" ;;
    az3-prefix) part="$w/robot-prefix/observed" ;;
    sim-prefix) part="$w/sim-prefix/observed" ;;
  esac
  for delay in 0 2000; do
    python -B -m cfsd.sensors.timed_replay --input "$part" --output "$w/feeds/$key-$delay" \
      --rate 1 --one-way-delay-ms "$delay"
  done
done
python -B reports/DIY-B/round6/audit_replay.py "$w/feeds" "$w/default" "$w/default-evidence.json"
python -B reports/DIY-B/round6/audit_replay.py "$w/feeds" "$w/quiet" "$w/quiet-evidence.json"
```

新片段的 D/E/C 联调用下列命令。按上表 SHA 私有解档三个同行目录，A/D/E 接 `observed` 或 `rig`，C 单独取 `evaluation`。室外包使用相同命令并替换目录。 [E 独立 KITTI 复现](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/bcb89c596ef1cf9fbdae0219d796af94db71f8e4/reports/DIY-E/round6/HANDOFF.md)

```bash
python -B -m cfsd.sensors.timed_replay --input "$w/kitti/observed" --output "$w/kitti-feed" --rate 1
PYTHONPATH="/private/D:$PWD" python -B -m cfsd.geometry.session_follow \
  "$w/kitti-feed" "$w/kitti-d" --packed --voxel .12 --points 48000 --samples 7000
PYTHONPATH="/private/E:$PWD" python -B -m cfsd.viewer.serve \
  --live-export "$w/kitti-d" --offline --deps /private/e/node_modules
PYTHONPATH="/private/C:/private/D:$PWD" python -B -m cfsd.enhance.clip_quality \
  "$w/kitti/observed/capture.json" "$w/kitti/evaluation/reference.json" "$w/kitti-score" --camera-id front
```

## Isaac 和异常证据

合成 64×40 ROS 2 bag 验证只读输入和校验链。有效、缺前视和迟到深度各给 4、3、4 批。TF/静态外参、深度单位、时钟和采集墙钟诊断保留。时钟回退与深度单位冲突分别正确退出 1。五个例子的原 SQLite、配置和记录元数据 SHA-256 转换后均相同。实机仍需 640×480 的 5 秒与同起点 30 秒录包，核对注册深度、实际 TF、原曝光、采集墙钟和掉帧。 [原始日志](logs/isaac-protocol.txt) · [实机录包入口](../round3/HANDOFF.md)

```bash
python -B -m cfsd.sensors.capture_sequence --variant short --output "$w/r2"
python -B -m cfsd.sensors.isaac_protocol --input "$w/r2" --output "$w/bag" --case valid
python -B -m cfsd.sensors.isaac_convert --format bag --input "$w/bag" --output "$w/episode" --seconds 5
python -B -m cfsd.sensors.isaac_convert --verify "$w/episode"
python -B -m unittest discover -s cfsd/sensors/tests -v
```

KITTI 第一次 `python -B -m cfsd.geometry.session_follow … --packed` 报 `ValueError: observation precedes session origin`。修正后的 D 原点取首个测量的最早 RGB/深度，B 保留 RGB 的原播放基准并等同批 OXTS 齐备。复测 D 全收 41 批。nuScenes 和 KITTI 原官方下载在云端返回 HTTP 403，IntRoLab A 的 Range 检查返回 HTTP 501，单个 A 样例通过常规下载与官方校验。 [原 D 错误](logs/kitti-first-error.txt) · [原始访问命令与报错](logs/candidate-access.txt) · [nuScenes 下载条件](https://www.nuscenes.org/data-format) · [官方 mini 场景列表](https://github.com/nutonomy/nuscenes-devkit/blob/master/python-sdk/nuscenes/utils/splits.py)

本组 **39/39** 测试通过，冻结 **251/251**。Isaac 实录、GPU 和 F 的 Vulkan/DLSS 独立排期。 [单元测试](logs/unit.txt) · [冻结检查](logs/frozen.txt) · [范围审计](AUDIT.md)
