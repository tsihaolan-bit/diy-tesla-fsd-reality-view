# DIY-P0-B-005 · 连续真实观测、时延对照与模型数据接口

Agent B，任务 v5.1，成果分支 `exec/diy-b-sensors`。任务提交 `70c87473890360d44ba7f37736dee2973546a6dc`，开发基线 `3c2353bb67bbac948759522b62a7aa6044884ce1`。首个可复跑输入提交 `fc6f12640153fb78994b221aff4d00dba42a335d`，两档重放、模型适配及联调工具提交 `dcca8e231afd43c8f2036850275a4421e59e7412`。 [任务单](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/70c87473890360d44ba7f37736dee2973546a6dc/tasks/TASK.md) · [首批交接](HANDOFF.md)

## 实测与缺项

| 项目 | 状态 | 结果 |
| --- | --- | --- |
| 连续真实移动机器人 | PASS | 30 秒窗口，247 对 640×480 实测 RGB-D，首尾跨度 29.986566607 秒，最大源曝光间隔 168.010037 ms。RGB 与深度最大差 18.670649 ms，轮式里程计最大取样年龄 20.689087 ms。映射相机的机器人位移轨迹累长约 12.43 m。 |
| 观测隔离和纯 DIY 联调 | PASS | 198 帧给 A/D/E，49 帧时间留出给 C。两档全部 198 批抵达 D，均完成 7 个几何快照、末块 48,000 点，并通过 E 软件浏览器末视角切换和 A 原片像素核对。 |
| 0 和 2,000 ms 应用层单向延迟 | PASS | 同一个队列实现、同一源时间表和输入哈希，1× 各投 198 批。两个接收端序列、逐批内容哈希和首末 SPZ 完全一致。到期前文件不可读，录段完成后队列排空。 |
| C 独立 CPU 评测 | PASS | C 用 49 个留出目标与严格较早的单相机观测做配准投影。原深度采样的共同有效像素中位数 215,476，源栅格两像素步长降到 53,913。 |
| 两个原版模型读取器 | PASS | StreetNVS 读 49 帧 832×480 条件 RGB、稀疏投影深度、未知掩码与 1 张参考图。AnyView-DVS 读目标和输入标定、41 帧 640×480 输入原片，CPU 预处理张量为 `[3,41,432,576]`。 |
| 连续真实道路 | FAIL | 官方 KITTI Raw 录段入口返回 HTTP 403。AV2 两扫和 KITTI 000008 保留为道路回归。主演示采用实录室内移动机器人。 |
| StreetNVS／AnyView-DVS GPU 推理和输出画质 | 未测 | CPU 验收覆盖读取、标定、输出形状与条件掩码，模型预测和显存/速度等待获准硬件及权重。单个物理相机以相邻时间曝光配对，同一时刻跨相机真值、实测 3D LiDAR 与全局真值位姿仍缺。 |

### 来源、对时和支持

IntRoLab AZIMUT-3 的原始时间来自 ROS 消息头。相机内参是配准 RGB-D 的 OpenNI CameraInfo，整数像素中心，`fx = fy = 525` 像素，`cx = 319.5`，`cy = 239.5`。深度 32FC1 的压缩逆 Z 还原后以毫米 PNG 存储，零值保留为无效，规范 Rig 以米输出。激光话题 `/jn0/base_scan` 为独立平面扫描，本次几何和条件仅取 RGB-D。位姿方向为 RDF 相机到 FLU 的 `odom`，用曝光前最近的轮式里程计和源头部关节 TF 组合，保留逐帧矩阵及采用的时间。建图相机采用以 RGB 相机为原点的 Rig 参考，另有真实车体外参字段。 [官方版本与样例](https://github.com/introlab/rtabmap_ros/releases/tag/0.23.13) · [官方 RGB-D 话题](https://github.com/introlab/rtabmap_ros/blob/ros2/rtabmap_demos/launch/robot_mapping_demo.launch.py) · [机器人平台来源](https://introlab.github.io/rtabmap/)

官方示例为一个 ZIP 内的单一 ROS SQLite bag。程序只解出该 SQLite 文件，仅处理请求窗口前后少量缓冲和五个指定 CDR 话题；从原始包开始约 60 秒选取 30 秒窗口。公开包大小 229,880,373 字节，发布页和本地的 SHA-256 一致。RTAB-Map ROS 代码采用 BSD-3-Clause，包内没有独立的媒体再分发许可。原图、深度、视频和派生地图在各自私有目录生成。 [代码许可](https://github.com/introlab/rtabmap_ros/blob/0.23.13/LICENSE) · [输入元数据](logs/robot.json)

每第五次曝光单独放入 `evaluation/`，映射端只收到 `observed/`、`rig/` 或到期发布的 chunk。模型清单为每个目标绑定一帧更早的源观测、双方 K、cam2world、实际曝光时间、RGB、深度、支持掩码和逐资产校验；49 对的 RGB 时间差为 98.865–137.064 ms。StreetNVS 以实测 RGB-D 的每四像素采样生成目标光轴 Z 投影，最近 Z 保留，未知区域黑 RGB/深度、白掩码。AnyView 输入仅含观测 RGB 和两条标定轨迹。训练域差异、实际与封装帧率和模型尺度在清单中声明；评测目标媒体仅在独立评测目录。所有生成结果只作为可选视觉层。 [StreetNVS 数据定义](https://github.com/StreetNVS/StreetNVS/blob/fd002eafa62589bd84d44f87e4fc8461fcec3354/data_processing/README.md) · [AnyView-DVS 入口与许可](https://github.com/TRI-ML/AnyView-DVS/blob/11b7189e81087017265a72777a409896ea9f4098/README.md)

### 30 秒同源延迟对照

| 实测项 | 0 ms 配置 | 2,000 ms 配置 |
| --- | ---: | ---: |
| B 回放与排空总长 | 30.001 s | 32.002 s |
| 发送 → 实际可读，中位 / P95 | 0.242 / 0.562 ms | 2,000.569 / 2,012.943 ms |
| 一度在途最多批次 | 1 | 15 |
| 接收 → D 完成，中位 / P95 | 124.173 / 2,464.215 ms | 105.268 / 2,106.920 ms |
| 首绘，从播放起点 | 3.859 s | 6.002 s |
| 首帧接收 → 绘制 / 发送 → 绘制 | 3.851 / 3.852 s | 3.991 / 5.991 s |
| 首绘时最新已发送曝光距画面几何截止，同一源钟 | 3.805 s | 5.871 s |
| 末几何侧视完成，从播放起点 | 61.884 s | 64.728 s |
| D 进程峰值 RSS | 43,620 KiB | 43,700 KiB |

B 两组均为 `normal`，固定延时从实际发送算到计划到达，发送端按源时间戳排程。发送、到期、实际可读与 D 完成来自同机单调钟，E 用浏览器 RTT 中点对齐同一时钟，前后锚点差最大 0.098 ms。按批次、曝光 ID 和几何截止联结。首绘均为 `az3-0000`，最后显示 `az3-0246`，浏览器原片 RGBA 与发送端解码像素一致。两档 E 丢弃发布均为 0，浏览器外部请求、页面错误、请求失败均为 0。软件渲染和历史几何切换耗时另列，逐帧绘制证明和源时间差可从日志查阅。 [实测关联](logs/delay.json) · [0 ms 发送](logs/send-0.jsonl) · [0 ms 接收](logs/receive-0.jsonl) · [2,000 ms 发送](logs/send-2000.jsonl) · [2,000 ms 接收](logs/receive-2000.jsonl) · [E 0 ms 绘制](logs/browser-0.json) · [E 2,000 ms 绘制](logs/browser-2000.json)

### 交接版本与哈希

| 项目 | SHA |
| --- | --- |
| A 浏览器探针 | `cdb32203cdab54c393d72cce21461524f924fe1b` |
| D 实时融合 / C 使用的 D 投影 | `2efeabbad02b3212e1bec7cf2fb1a2e7a8d34ade` / `89f1d817f6f9a35c2e5d02ea3de9cfb9abe6faf1` |
| E 实时发布与 SwiftShader 浏览器 | `e311c46a6f046712be8c022b0aa36ee30c526c41` |
| C 独立留出 | `06d3603b913e3945e58b4c173f49eea7cd27f676` |
| StreetNVS / AnyView-DVS 官方读取器 | `fd002eafa62589bd84d44f87e4fc8461fcec3354` / `11b7189e81087017265a72777a409896ea9f4098` |
| 源 ZIP / 解压 SQLite SHA-256 | `efed08b29c3196e095f5e54d1bb0020c25b7126b2cf5b6c52f4db79d9ac53b8b` / `b233777634dea8207677d7a76d76718b43bc7043f03d061f6c332f12a9e07be8` |
| 映射索引 / 留出索引 | `5367977d486ac351f7e0aa64d6baf882482dd498ec98e7114735fb98ba3bee58` / `9286a5952c0567ac386935cb24ef2af4909ea97d6b0c1501361230624f0c11b0` |
| Rig 索引 / `observations.json` | `69663f10f54290572afb89c63e57fc9301c13b4181bffc1b416bc9d798ba86ab` / `bed1b8b5e143c5a3f8af5e0a17f5db0593209ce258cb45f9412a879aa526c0a2` |
| 实时首包 / D 首 SPZ / 末 SPZ | `1778573ecf217b60911bcf45c17e809628c1629bf1ba4c400c309bde914bbcb5` / `07882ea36f489e5b9d1f2fa425565dc01c21a874e9808f6354136807523e39ba` / `9ccabce275a94846bdb1c2f1c2eba55e20f341f7492d70a163477dd9bb890606` |
| 两档 D 索引 / E 末原片 RGBA | `dadc51b5cb0fafad7d57dd8a632d3c61af5efa8528dfc93339c42c326ffde7b5` / `6f398f32709aa7726cf4cc82bfeb5d3376a5892d34ea8ec85d7f99566e1052ed` |
| 两模型共用清单 / StreetNVS 输入索引 / AnyView 输入索引 | `d265a8bfdf297334603f5b9d19229b2b3d65934ec4c817a2b616bc935f06669f` / `99d95a5336650eac6cc5c5f9e0d325b18cab2fbe3ce942f6c85fc21c12bbedcb` / `351793e48dfb1c5570b2e4a4d41aba5f2eeb44a0d60d77e1d58eaffb5a430a93` |

StreetNVS 官方读取器逐帧检查黑白掩码，13,128–15,396 个支持像素，未知部分深度和 RGB 均保持零值。AnyView-DVS 官方入口通过了两条 c2w 反演、第一目标坐标锚定和实图缩放。两种不同长度的输入使用相同留出序列的共同前 41 对，后续 GPU 对照须注明 StreetNVS 的输入上下文为 49 帧。C 的纯 DIY 对照使用同一份 B 映射/评测输入，在 CPU 上生成对照 GIF 与全部 49 个目标的原生像素指标。 [模型指纹](logs/model_indexes.json) · [官方 CPU 加载回读](logs/model_loaders.json) · [投影支持记录](logs/street_support.json) · [C 评测指标与逐帧指纹](logs/c_review.json)

## 复跑命令

在 Agent B 成果分支根目录运行。导入使用 rosbags 0.11.3、Python 3.12.14、NumPy 2.3.5、Pillow 13.0.0。浏览器测试使用 Chromium 156.0.8078.79 软件 WebGL、Playwright 及已有的受锁定 Three.js/Spark JS 包。模型加载检查使用私有 CPU PyTorch 2.7.1、PyAV 19.0.2、OpenCV、imageio 和 FFmpeg。

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=
w=$(mktemp -d)
python -m venv "$w/venv"
py="$w/venv/bin/python"
"$py" -m pip install -r cfsd/sensors/requirements-bag.txt
"$py" -B -m cfsd.sensors.robot_capture --output "$w/robot"
"$py" -B -m cfsd.sensors validate-recording --data "$w/robot/rig"

# 使用含 Playwright 的 Python，NODE_MODULES 指向 E 的已锁定本地依赖。
bash reports/DIY-B/round5/repro_pair.sh "$w/robot" "$w/pair" /private/e/node_modules
python -B reports/DIY-B/round5/compare_delay.py "$w/pair" "$w/delay.json"
"$py" -B -m unittest discover -s cfsd/sensors/tests -v
```

仅跑投递或更改延迟时，执行 `python -B -m cfsd.sensors.timed_replay --input "$w/robot/observed" --output "$w/feed" --case normal --rate 1 --one-way-delay-ms 2000`。要查看已缓存的纯 DIY 记录，在已运行过联调脚本后使用 `PYTHONPATH="$w/pair/E:$PWD" python -B -m cfsd.viewer.serve --offline --live-export "$w/pair/0/d" --deps /private/e/node_modules`，打开本机 `http://127.0.0.1:8775/sync?live=1`。C 的纯 DIY RGB/投影/留出对照及私有 GIF 用下面命令复跑。同行代码均使用上表固定版本解档。 [C 官方交接脚本](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/06d3603b913e3945e58b4c173f49eea7cd27f676/reports/DIY-C/round5/HANDOFF.md)

```bash
PYTHONPATH="/private/C:/private/D:$PWD" python -B -m cfsd.enhance.clip_quality \
  "$w/robot/observed/capture.json" "$w/robot/evaluation/reference.json" "$w/quality" --camera-id front

# 使用已安装 CPU PyTorch、PyAV、OpenCV、imageio 和 FFmpeg 的私有环境。
cpu=/private/model-cpu/bin/python
"$cpu" -B -m cfsd.sensors.model_inputs --observed "$w/robot/observed" \
  --evaluation "$w/robot/evaluation" --output "$w/models"
"$cpu" -B reports/DIY-B/round5/check_model_loaders.py \
  --streetnvs /private/StreetNVS --anyview /private/AnyView-DVS \
  --models "$w/models" --out "$w/loader.json"
```

StreetNVS 推理扩展采用 Apache-2.0，权重的使用条款须由有权限的人员按模型卡核对，AnyView-DVS 代码采用 CC BY-NC 4.0，发布权重采用 NVIDIA Open Model License。GPU 复验应确认两种官方原入口对同一清单的首末画面、同一目标姿态的支持/未知区以及峰值显存、吞吐和画质。真实同步多相机道路对照需要有许可、可下载的相机、3D LiDAR 和连续位姿。个人 Isaac 与 Vulkan/DLSS 留给独立排期。 [StreetNVS 模型卡](https://huggingface.co/zfkuang/StreetNVS) · [AnyView-DVS 官方许可与权重说明](https://github.com/TRI-ML/AnyView-DVS/blob/11b7189e81087017265a72777a409896ea9f4098/README.md#license)

连续道路的失败命令与原始错误如下。TUM Pioneer 官方入口也返回 403，完整网络证据见日志。 [访问日志](logs/road_access.txt)

```text
$ curl -fsSIL --max-time 10 https://s3.eu-central-1.amazonaws.com/avg-kitti/raw_data/2011_09_26_drive_0001/2011_09_26_drive_0001_sync.zip
curl: (22) The requested URL returned error: 403
HTTP/1.1 403 Forbidden
```

37 项本组测试通过，冻结校验覆盖 251 文件、0 问题。原项目与两模型上游仅作只读输入，累计、本轮差异及旧报告检查见审计。正式集成待负责人批准。 [单元测试](logs/unit_tests.txt) · [审计](AUDIT.md) · [冻结校验](logs/frozen.txt)
