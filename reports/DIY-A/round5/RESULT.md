# DIY-P0-A-005 · 连续实录与纯 DIY 延时对照

在私有云 CPU 上完成 29.987 秒真实机器人 RGB-D 的纯 DIY 离线交互回放和原版程序合成视觉参照。基于同一合成 30 秒源完成 0 ms 与 2,000 ms 的单向传输计时。实录的实时自动追平仍有超时，两个模型已通过官方 CPU 数据入口。

- 正式 v5.1，任务提交 `a8165a1857083aeb73d8ebc22965e09ce632c63e`，开发基线 `c8b81fe22e1a5e211602f05be996fa2842e7cee6`，成果分支 `exec/diy-a-repro`。 [任务单](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/a8165a1857083aeb73d8ebc22965e09ce632c63e/tasks/TASK.md)
- 第一份可运行原版视频与命令发布于 `cdb32203cdab54c393d72cce21461524f924fe1b`。公开室内备用观测交接于 `c367dae25a601b3668ee76b68073836e542c0961`。 [首发交接](HANDOFF.md) · [复跑命令](RUN.md) · [模型接口](MODELS.md)
- 实录导入固定 B `fc6f12640153fb78994b221aff4d00dba42a335d`。主轮重放 B `dcca8e231afd43c8f2036850275a4421e59e7412`，D `2ad89090f37d74dcb78c8d156aba5e3011bd09dd`，E `be6949d7fda82ce8318fed614706c7bbbc5c51af`。不同验证使用的实际 SHA 随每份 JSON 留证。

## 连续实录与视觉参照

| 样例 | 素材和实测边界 |
| --- | --- |
| 原版 DIY 视觉参照 | 60 帧程序合成街道、固定 55,000 个静态点、每帧至多 3,000 个动态点。实际进行了跟随、历史跳转、播放暂停和俯视。H.264 长 30.04 秒。 [MP4](video/original-diy-lite.mp4) · [快照/操作哈希](evidence/original-diy-lite.json) |
| AZIMUT-3 主实录 | IntRoLab 官方示例窗，真实室内移动机器人。247 对 640×480 OpenNI RGB-D，建图 198 帧、时间留出 49 帧，真实跨度 29.986566607 秒。使用原始曝光、注册毫米光轴深度、轮式里程计和头部 TF，位姿是里程计估计。没有使用 2D 激光和留出资产建图。 [输入、源和许可](evidence/robot-source.json) |
| Stanford Lounge 备用 | 只取约 38.69 MB 的 HTTP Range 数据，包括真实手持室内的 61 对 640×480 RGB-D 和独立 3 个留出。时间由原始帧次和作者的标称 30 Hz 算出，跨度 10.000 秒，硬件曝光时刻缺失。 [来源与校验](evidence/lounge-source.json) · [数据作者](https://qianyi.info/scenedata.html) |
| 真实道路补测 | D/C 使用 KITTI 04 的 5.208 秒短窗，41 帧融合、10 帧留出、9 个 D 快照。Karlsruhe 周边实车彩色左相机、Velodyne HDL-64、P2/Tr、序列帧时刻和官方 odometry 参考位姿。派生预览随 KITTI CC BY-NC-SA 3.0 并署名 Geiger 等人。该短窗已有 D/C 的发布证据，A 的 30 秒同口径道路链未测。C 的 AV2 两扫间隔 100.196 ms，3,174,400 个像素中 72 个共同支持。 [KITTI 来源、许可和复跑](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/6713726fbb082ab544e92b2d177e1016c53b369d/reports/DIY-D/round5/road/README.md) · [AV2 双帧检查](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/b71791ebd6865180120620b9a937f14e9be97bfe/reports/DIY-C/round5/HANDOFF.md) |

真实机器人最明显的里程计转向位于源相对 9.958–10.958 秒，1 秒内航向变化约 3.09°。以 0.03 m/s 为阈值，本段未见停车。原版街道和实录使用不同轨迹和来源，视觉参照单独展示。机器人原始媒体与派生回放只在私有目录生成，示例包未附媒体再分发许可。Stanford Lounge 的作者允许署名使用。 [官方示例](https://github.com/introlab/rtabmap_ros/releases/tag/0.23.13) · [Stanford 条款](https://qianyi.info/scenedata.html)

固定 B 的源时钟后，D 收完并应用全部 198 个批次，共发布 7 个快照，末块 40,000 点。定时轮从准备到完整 D 输出 145.006 秒，末批可读到最后几何发布 37.505 秒，待消费积压峰值 86 批，D 进程 RSS 峰值 48.47 MiB。早期 E 轮首绘距开始 65.384 秒，早于末批 21.479 秒。新版实时轮未通过最后画面验收，保留原始失败。随后使用同一个完整 D 索引在 E 的静态浏览器回放，实际画出首、中、末几何并逐像素核验原片 `az3-0000`、`az3-0170`、`az3-0246`。对中段历史几何切到虚拟侧视，产生 12,665 个变化像素，独立计时 4.064 秒。 [D 实时回执](evidence/robot-verified/demo.json) · [E 离线原片哈希和实绘回执](evidence/robot-closed/closed-replay.json)

备用真实室内 Lounge 的 61 批全部通过实时链路。首个有效像素距准备起点 40.735 秒，晚于末批 1.018 秒，末批后追平 13.124 秒，侧视 23.217 秒，D 发布 30,773 点。独立标注的 R4 Redwood 渲染室内样例不计入实录。 [备选实时回执](evidence/lounge-timed/demo.json)

最终 H.264 实录用 E `5a56f957273922d3e5ea8e4bce3e8a9b521df60e` 重放同一个已完成的 D 索引。首、中、末分别检出 3,873、14,073、13,394 个有效几何像素，中段侧视在 7.794 秒内取得 12,665 个有效像素，原片仍与 B 的对应帧相同。录屏 49.875 秒、960×672，保留实际操作的等待时长。视频只在私有运行目录生成，按复跑命令得到 `robot-record-latest/operation.mp4`。 [最终实绘与视频 SHA-256](evidence/robot-offline-delivery/closed-replay.json) · [视频格式](evidence/robot-offline-delivery/probe.json) · [复跑命令](RUN.md)

## 单向延时对照

重放保持 1×、同一 64×40 前向路线、相同 K 和显示点数设置，固定 B 队列注入单向 0 或 2,000 ms。两档各投递 300 批，附加丢包、限速和随机抖动关闭。以同一主机单调时钟记录首批发送、每批实际可读及浏览器确认的绘制。A 用 D 实际发布的同一截止和 B 批次关联。全量传输分布有 300 个样本。几何绘制分布只统计进入同一窗口的独立可见快照，各 3 个样本，小样本 P95 取最近秩。

| 计时项 | 0 ms | 2,000 ms |
| --- | ---: | ---: |
| 发送→接收中位数 / P95 | 0.305 / 9.799 ms | 2,002.900 / 2,022.526 ms |
| 接收→绘制中位数 / P95 | 23.544 / 28.164 s | 31.332 / 37.585 s |
| 发送→绘制中位数 / P95 | 23.544 / 28.164 s | 33.335 / 39.585 s |
| 首次显示，距首发 | 9.476 s | 10.710 s |
| 历史首块切侧视 | 1.495 s | 2.354 s |
| 末次显示，距首发 | 53.472 s | 63.238 s |
| 末批接收后追平 | 23.544 s | 31.332 s |
| 传输在途峰值 | 1 批 | 22 批 |
| 已绘采样的最大源曝光－几何差 / 最终差 | 11.700 / 0 s | 11.700 / 0 s |

两档使用同一历史首块，在源对齐约 16 秒发起历史操作。正常路径在约 23 秒允许恢复，且须等历史像素得到确认。演示标注 9–19 秒合成转弯，合成源时刻、原片和几何截止分别显示。端到端差含 CPU 融合、浏览器队列和驱动观测延迟。 [0 ms 原始计时与逐批发送](evidence/delay-pair-zero/demo.json) · [接收](evidence/delay-pair-zero/receipts.jsonl) · [2,000 ms 原始计时](evidence/delay-pair-high/demo.json) · [接收](evidence/delay-pair-high/receipts.jsonl)

并排录屏由同样参数的两次独立 UI 操作生成，H.264 1280×500、73.125 秒。两栏按首发对齐，各有约 0.26 秒未收到 CDP 屏幕帧，画面明确标为等待首个录制帧。在录屏执行中 0 / 2,000 ms 的首绘距首发 6.253 / 7.637 秒，历史侧视实际点击落在 23.145 / 26.662 秒，原因是脚本必须确认历史几何与原片就绪后再点击。两栏在输入停止后分别于 43.784 / 46.173 秒画出末帧。这次录屏数字单列，定时对照见上表。 [双栏 MP4](video/delay-comparison.mp4) · [源对齐、哈希和录屏 SHA](evidence/delay-comparison/pair.json) · [转弯、首绘、操作和末帧事件](evidence/delay-comparison/events.csv)

## CPU 档位、冷/热与失败

环境为私有 Linux 云端，Intel Xeon Platinum 8573C，5 个可见逻辑 CPU，Chromium 156.0.8078.79 / ANGLE SwiftShader。各定时实验使用独立进程、新浏览器上下文与输出目录。相同 JS 缓存留存，OS 页缓存未清空。定时和录屏分别运行。极限档是去掉来源节奏等待的离线实验。

首绘、D 完成和总时长从输入暂存开始算。领先为末批接收减首绘时刻，负值表示在末批之后。追平从末批接收到真实末块绘制。积压按 B 批次已经可读、D 尚未应用计算，独立于 D 乱序缓冲。RSS 监测 D 进程。64×40 关键档取三轮中位数，其余为一次实际运行。

| 前向档位 | 模式 / 次数 | 批数 | 首绘 s / 领先 s | 追平 / 切视角 s | 积压 / RSS MiB | D 完成 / 总 s | 末点数 / 丢弃测量 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 64×40，30 s | 源节奏 / 3 | 300 | 11.485 / +25.060 | 17.351 / 2.427 | 10 / 43.94 | 37.675 / 60.198 | 22,248 / 0 |
| 64×40，30 s | 极限 / 1 | 300 | 12.935 / −5.652 | 28.382 / 18.460 | 263 / 43.45 | 19.740 / 56.091 | 22,248 / 0 |
| 320×240，3 s | 源节奏 / 1 | 30 | 12.290 / −3.512 | 8.341 / 8.699 | 6 / 37.83 | 9.728 / 27.037 | 9,570 / 1,752,318 |
| 320×240，3 s | 极限 / 1 | 30 | 10.634 / −6.223 | 12.119 / 11.015 | 30 / 37.73 | 7.580 / 29.442 | 9,570 / 1,752,318 |
| 640×480，3 s | 源节奏 / 1 | 30 | 12.162 / −3.448 | 7.493 / 5.008 | 5 / 46.57 | 10.237 / 22.756 | 9,826 / 8,089,136 |
| 640×480，3 s | 极限 / 1 | 30 | 12.754 / −6.580 | 12.264 / 1.920 | 30 / 47.00 | 9.380 / 22.231 | 9,826 / 8,089,136 |

64×40 源节奏三轮都从首块画出像素且早于末批，追平为 15.223、17.351、47.542 秒。320/640 原生窗口用同一源段与相同上限，每批至多 12,000 样本、全图至多 40,000 体素点、体素 .12 m。它们都完成末画面和侧视，3 秒短窗首绘均晚于末批。点数和丢弃量随分辨率变化，墙钟数据包含固定启动开销和输出稀疏的影响。 [逐轮数字](evidence/run-metrics.json) · [64×40 三轮](evidence/baseline-64/demo.json) · [320×240](evidence/320-source/demo.json) · [640×480](evidence/640-source/demo.json)

第五轮复跑原版 1,407,714 静态点的冷、热组合，达到真实冷首帧后停在截图阶段，220 秒总限时到达，返回 124。另用 `--history-only` 跳过截图，首绘 25.357 秒，130 秒总限时到达时停在 `history_jump`，返回 124。轻量档历史任务通过，首绘 6.655 秒、历史跳转 5.156 秒、播放暂停 14.583 秒。第二轮轻量档同浏览器热首绘 3.655 秒，全量热首绘 4.938 秒。本轮全量热启动未完成。 [本轮组合超时](evidence/original-full-220s.json) · [全量历史超时](evidence/original-history-full.json) · [轻量本轮](evidence/original-history-lite.json) · [第二轮冷/热记录](../round2/RESULT.md)

- 初次真实输入被 A 暂存拒绝，原始错误为 `Unexpected observation resource field: support_path`。白色有效的 B 支持掩码已纳入校验与暂存，只有名单中的文件可读。
- 实录第一次完整 D 建图配早期 E，最终三维画出后原片为空。最后 RGB 与深度相差 32,780 ns。E 后续版本按 D 已绑定的 RGB 检查同步，A 也可从完整 D 输出另行核验原片与实际绘制。最新实时尝试在 55 秒阶段预算内未观测到末块绘制。 [D/E 阶段失败](evidence/robot-final/demo.json) · [新版实时失败](evidence/robot-verified/demo.json)
- 延时初版在动态追随中切侧视超过 45 秒回调等待。固定回到已核验的历史首块并等待原片解码后，正式对照两档均取得侧视像素事件。 [初次高延时失败](evidence/delay-high/demo.json)
- E 最新成果第一次在同一 D/B 输入上通过首、中实绘，侧视 45 秒内未收到 `view_switch_drawn`。最终重录直接核验相同快照 ID、相机位置变化及实际帧缓冲，完成离线侧视和末帧。这次重录未改变实时自动追平的失败结论。 [初次复检](evidence/robot-closed-release/closed-replay.json) · [直接实绘复检](evidence/robot-offline-delivery/closed-replay.json)

## 留出评分与后续模型

A 用 C `06d3603b913e3945e58b4c173f49eea7cd27f676` 和 D 的投影例程 `89f1d817f6f9a35c2e5d02ea3de9cfb9abe6faf1`，在原始 640×480 的 49 个隔离实测目标上投影最近因果 RGB-D。10,648,917 / 11,376,419 个有效实测深度有共同支持（93.61%），逐帧深度绝对误差中位数再取中位数为 0.0164 m，按共同像素加权的 RGB MAE 为 3.415。双轴按 2 采样时，仅保留 2,664,518 个共同像素，投影计算从 6.101 秒降至 1.306 秒。此对照量化稀疏采样损失。 [A 的逐帧回执](evidence/c-robot-quality/quality.json) · [核对时间](evidence/c-robot-quality/timings.json)

A 随后用 C `014d9a9b063cb2a74510349d4e2675f5ac27368c` 对本轮录像所用的 D 地图索引打分。49 帧用严格早于独立实测目标的最近地图，共涉及 6 个历史快照，284,608 / 11,376,419 个实测有效深度有共同支持（2.50%）。逐帧深度中位数和 P95 各自再取中位数为 0.1072 / 0.4899 m，按共同像素加权的 RGB MAE 为 22.485。 [A 同一 D 地图的留出评分](evidence/c-robot-maps/map-scores.json)

C 用相同 B 源录制与留出独立重建的 D 历史地图共同支持为 512,467 / 11,376,419（4.50%）。道路 KITTI 04 短窗共同支持 17,270 / 202,332（8.54%），10 个留出帧深度 P95 的逐帧中位数 14.353 m。测量不足区域保持未知。 [C 历史地图和道路结果](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/014d9a9b063cb2a74510349d4e2675f5ac27368c/reports/DIY-C/round5/RESULT.md)

A 通过 AnyView-DVS 官方 `load_episode` 和 Plücker 射线，41×480×640×3 的源 RGB，两个 `[6,41,48,64]` CPU 射线张量，目标原片保持在留出目录。StreetNVS 官方加载了 D 修正的 49 帧条件，125,440 个掩码像素与度量支持一致。早期 D 包的掩码反向，正式条件按黑色已观测、白色未知。D 还在同一实录上另有一参考图、49 帧条件的 CPU 读取证据。真实两模型同目标路径的配对输出待获准 GPU 与权重许可验证。 [A AnyView](evidence/anyview-cpu.json) · [A StreetNVS](evidence/street-cpu.json) · [共同输入哈希](evidence/model-inputs.json) · [D 实录条件](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/2ad89090f37d74dcb78c8d156aba5e3011bd09dd/reports/DIY-D/round5/street-real.json)

个人机待测项目如下。

- Isaac 录制 30 秒以上、含转弯或停走的 RGB-D 和位姿。导入后核对同钟时间、深度单位、K、相机外参和 RGB/depth 顺序，在 640×480 重跑源节奏与历史侧视。
- 在本机用相同源重复 0 / 2,000 ms，核对首绘、末块自动追平、历史侧视和页面媒体时钟。另测原版全量档历史跳转。
- 权重许可和算力获准后，固定同一真实留出窗、目标轨迹和 DIY 回退。验证 StreetNVS / AnyView-DVS 的可选图层、未知区标注、失败回退和目标视角收益。F 的 Vulkan/DLSS 保持独立排程。实验室 GPU、实车控制和模型推理本轮未运行。

项目保护记录包括原始仓库头、R5 任务和主分支、冻结资源和分支路径。 [保护证据](evidence/protected.log) · [本轮文件清单](evidence/files.txt) · [输入和输出哈希](evidence/hashes.json)
