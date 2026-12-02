# DIY-P0-A-006 · 连续实录追平、单向延时与独立短窗

本轮从 A 的第五轮验收提交接续。任务 v6.2，任务提交 `347f584e8e0d025a4077ede19a95aedb620cf283`，开发基线 `7a0fb763211df4ecdb57269798989a75377a6771`，成果分支 `exec/diy-a-repro`。第一份 5 秒实录可复跑交付 `2cef78c0d0a4ae3e06c05d92ea210b2b9e7480ce`。 [任务单](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/347f584e8e0d025a4077ede19a95aedb620cf283/tasks/TASK.md) · [首份交接](HANDOFF.md) · [完整命令](RUN.md)

## 固定输入与环境

| 用途 | 固定提交或指纹 |
| --- | --- |
| B 导入与逐批发布 | `38f209164a8915bd48eae9975c00770b5e985218` |
| D 增量几何与持久导出器 | `97ef3c48cb1cc4dd1a5719993f14bba46d936777` |
| E 确认有效像素与相机状态 | `77ef8577551aafff98ece7505a8d54e1e36a2731` |
| C 独立留出验收 | `44acab85635c0da78707476ea033e10ffefb8a13` |
| AZIMUT-3 映射、留出 | `5367977d486ac351f7e0aa64d6baf882482dd498ec98e7114735fb98ba3bee58` / `9286a5952c0567ac386935cb24ef2af4909ea97d6b0c1501361230624f0c11b0` |
| KITTI 映射、留出 | `d6c0684354e2ee4b7bb3bb1a64e1a870dec5383997e394a2f90d52758d49cfba` / `f5bae12c617ef7e9d64142a470ebad7d54cfba3fc9a8998f60bd7d78dd5cbdea` |

Intel Xeon Platinum 8573C，云端可见 5 个逻辑 CPU，Chromium 156.0.8078.79 / ANGLE SwiftShader 软件 WebGL，画布 198×123。每轮使用新的私有输出和新的浏览器进程，同机单调时钟连接 B 投递、D 的 Web 索引发布和 E 的画布核验。A 入口从暂存源数据之前起计，包含规范化、服务启动和重放。原始采集时钟单独保留。 [A 逐轮证据、输入和输出哈希](evidence/metrics.json)

## AZIMUT-3 主线

从固定 IntRoLab 官方样例重新导入 640×480 配准 OpenNI RGB-D 和轮式里程计、头部 TF。真实首尾 **29.986566607 秒**，198 个映射曝光、49 个独立留出。5 秒前缀已先通，33 批进 D，首绘 17.475 秒、D 完成 17.673 秒，末批后追平 6.917 秒。真实媒体按发布条款留在私有目录。 [输入回执](evidence/robot-fresh-source.json) · [前缀](evidence/prefix-pilot/demo.json)

0 ms 档三次均自动确认末帧 `az3-0246`，每次 D 接收并应用 198 批，三次都先从首块 `az3-0000` 绘制有效像素，早于末批约 25.7 秒。随后验证末块的侧视交互，计时轮未操作历史时间轴。

| 独立重复 | 从暂存到首个有效像素 | 从暂存到完整几何 | 从暂存到可交互末帧 | 末批接收至自动末绘 |
| --- | ---: | ---: | ---: | ---: |
| 1 | 45.870 s | 72.866 s | 88.850 s | 13.130 s |
| 2 | 41.326 s | 67.976 s | 79.353 s | 8.026 s |
| 3 | 44.156 s | 71.391 s | 87.608 s | 13.672 s |
| 中位数 | 44.156 s | 71.391 s | 87.608 s | 13.130 s |

复用第五轮的 .08 m 体素、12,000 单批采样上限、40,000 点上限。三轮各丢弃 43,575,447 个超过上限的像素采样，D Web 索引及末块 SPZ 也与第五轮实录逐字节一致。第五轮同档 D 完成 145.006 秒且实时末绘超时。第六轮同时更新了点云流水线、导出器和显示器，旧轮对照不能把改善归给单一改动。同版 D 的冷/热对照另列。 [本轮分阶段计时](evidence/robot-0/stages.csv) · [第五轮结果](../round5/evidence/robot-verified/demo.json)

| 同源墙钟对照 | 0 ms，第 1 / 2 / 3 轮 | 2,000 ms |
| --- | --- | --- |
| 到达并应用批数 | 198 / 198 / 198 | 198 |
| 发送到接收，中位数 | 0.292 / 0.253 / 0.281 ms | 2,000.648 ms |
| 发送到接收，P95 | 0.766 / 1.277 / 0.900 ms | 2,013.381 ms |
| 可确认的新几何绘制样本 | 6 / 5 / 6 | 6 |
| 发出到绘制，中位数 | 6.526 / 5.851 / 8.405 s | 10.268 s |
| 首发至首绘 | 4.172 / 4.305 / 3.812 s | 5.913 s |
| 首发至自动末绘 | 43.117 / 38.013 / 43.658 s | 46.692 s |
| 暂存至完整几何 / 可交互末帧 | 71.391 / 87.608 s（中位数） | 71.783 / 88.807 s |

四轮 B 送出 198 个完全相同的批次内容、顺序和源时标，按这些字段归纳的共享指纹为 `707e325ea7bf863f219b08fafaaee6bf84e5b6a69b8475f4db174fd162c1fb77`。D 的最终 Web 索引和 SPZ 相同。几何绘制只统计实际出现的快照，跳过中间绘制不会丢失输入或最终状态。实测端到端差包含浏览器与进程竞争，发送至接收的差最直接检验注入时延。 [0 ms 原始回执](evidence/robot-0/demo.json) · [2,000 ms 原始回执](evidence/robot-2000/demo.json)

用同一 B/D/E、同一输入和同一采样上限关闭持久导出器再跑一次。冷导出和三次热导出末块均为同一 SPZ。D 消费到结束的墙钟为 32.726 秒（冷）和 31.797 秒（热中位数），末批接收后到 D 最后发布为 1.746 秒和 1.060 秒。整条交互墙钟为 86.464 秒和 87.608 秒。一次冷跑和三次热跑显示导出阶段有差值，整条交互未测得一致的加速。 [冷对照](evidence/robot-cold/demo.json) · [逐轮输入和末块哈希](evidence/metrics.json)

## 两段独立采集

| 采集 | 载荷、导入和建图 | 从暂存到首绘 | 到完整几何 | 到可交互末帧 |
| --- | --- | ---: | ---: | ---: |
| KITTI Raw 0009 | 只下载固定镜像中必要资产，导入通过，D 收齐 41 批，末帧 `kitti-0009-0050` | 28.451 s | 30.210 s | 42.610 s |
| IntRoLab outdoorA，OpenCV 4.13 | 下载官方单一 SDK 样本，导入通过，D 收齐 96 批，E 核验原片及末帧侧视 | 25.798 s | 37.036 s | 47.674 s |
| IntRoLab outdoorA，OpenCV 5.1 | 与 B 的输入逐项对齐，再跑通过，D 收齐 96 批，E 核验原片及末帧侧视 | 25.641 s | 36.326 s | 47.337 s |

两条短窗均独立运行。KITTI 复测在调度切换后短暂与另一条归档录屏共用 CPU，单点墙钟单列。两条运行的投递与几何均收齐。E 为实绘抽查和后续操作合并部分中间快照，源观测未丢。 [KITTI 修正复跑](evidence/kitti-retry/demo.json) · [outdoorA 实测](evidence/outdoor-e2e/demo.json)

KITTI Raw `0009` 来自德国 Karlsruhe 道路，固定镜像只含 51 个同步载荷集。CAM02、Velodyne HDL-64E、OXTS GPS/IMU 和当天标定参与。按标定做刚体投影并保留最近轴向深度，未做逐点去畸变。相机首尾 5.171943 秒，共有窗 **5.155388 秒**，41 个映射，10 个留出。KITTI 媒体条款 CC BY-NC-SA 3.0，公开引用注明 Geiger、Lenz、Stiller、Urtasun 等。 [输入与矩阵](evidence/kitti-source.json) · [采集与许可](https://registry.opendata.aws/kitti/)

outdoorA 为 IntRoLab 另一趟室外机器人采集。双侧 Bayer、CameraInfo 和 TF 使用原记录时标。用 0.119692 m 双目标定基线估计深度，用米制双目视觉里程计估计位姿。源实际 **14.873282 秒**，96 帧映射、24 帧留出。官方 SDK 允许本地示例复跑，ZIP 未注明单独再分发许可。 [A 本地输入回执](evidence/outdoor-source.json) · [官方样例](https://github.com/introlab/rtabmap_ros/releases/tag/0.23.13)

outdoorA 首次在已有 OpenCV 4.13.0 下实跑，尽管原包和传感器时长相同，其映射、留出和 Rig 哈希与 B 不同。再用 B 的 OpenCV 5.1.0（CPU 轮包 5.1.0.95）从原包生成，映射、留出和 Rig 三个索引均与 B 完全相同。 [4.13 生成清单](evidence/outdoor-source.json) · [5.1 对齐清单](evidence/outdoor-bitwise-source.json) · [同输入端到端](evidence/outdoor-bitwise-e2e/demo.json)

C 用独立留出评估同一来源，报告 KITTI 和 outdoorA 的逐帧共同支持、深度误差和源指纹。连续 10–30 秒真实道路和第二趟独立道路仍未取得。B 拉取官方 KITTI 原始归档和 nuScenes mini 的记录均为 HTTP 403。 [C 评测](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/44acab85635c0da78707476ea033e10ffefb8a13/reports/DIY-C/round6/RESULT.md) · [B 网络原始证据](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/38f209164a8915bd48eae9975c00770b5e985218/reports/DIY-B/round6/logs/candidate-access.txt)

## 实际操作录像与回归

0 和 2,000 ms 各另外运行一次实时录屏。同样的 B/D/E、采样参数和几何索引，视频从各自的首批发送时刻对齐，H.264 1280×500、24 fps、59.500 秒。两个操作分别暂停、回看 `az3-0000`、切历史侧视，再实际画出最新的 `az3-0246`。原片 ID 和轮内几何截止随画面显示，墙钟与事件表对齐。

| 操作录屏，首发起算 | 0 ms | 2,000 ms |
| --- | ---: | ---: |
| 自动末绘 | 38.550 s | 42.583 s |
| 暂停实时 | 45.297 s | 48.477 s |
| 历史侧视有效像素 | 49.203 s | 52.478 s |
| 恢复后证实最新像素 | 53.097 s | 57.125 s |

完整录屏和两条短窗的原片/地图回放按许可在私有环境生成。 [匹配后的事件表](evidence/retry-comparison/events.csv) · [录屏哈希与对齐](evidence/retry-comparison/pair.json) · [视频规格](evidence/retry-comparison/probe.json) · [私有生成命令](RUN.md)

KITTI 的 D 索引离线抽验两个不同截止的几何和原片，侧视检出 8,067 个有效像素。outdoorA 的 4.13 输入另行离线抽验三个截止，首、中、末均匹配原片。 [KITTI 私有录屏哈希](evidence/kitti-replay/closed-replay.json) · [outdoorA 私有录屏哈希](evidence/outdoor-replay/closed-replay.json)

保留了第五轮 64×40、300 批合成回归。按第五轮 .12 m、400,000 样本、150,000 点上限复跑，输出 22,248 静态点，D Web 索引与旧轮逐字节一致。首绘 9.585 秒，D 完成 35.690 秒，可交互末绘 43.709 秒。另用机器人采样参数通过一次，末块为 40,000 点，后者单列。ROS 2 合成录包用同一入口转入 B→D→E，四批全部实绘到可交互末帧。 [同参数合成回归](evidence/synthetic-r5-budget/demo.json) · [机器人参数合成](evidence/synthetic-0/demo.json) · [ROS 2 协议实跑](evidence/synthetic-ros-retry/demo.json)

## 失败与个人机待验

- KITTI 首次用 `cfsd.repro.demo run --sample capture --b-feed --warm-export`。D 和 E 已绘出记录的末块，A 的原片校验报 `B source exposure or D/E cutoff identity differs`。RGB 曝光为 `1317042510139874304` ns，实际几何发布截止为晚到的 OXTS `1317042510149705771` ns。A 校验改为核对发布截止，同时保留原 RGB 身份、原片哈希与观测不晚于截止的约束。原样复跑通过。 [首次失败](evidence/kitti-e2e/demo.json) · [修正后](evidence/kitti-retry/demo.json)
- 初次两档 `--record-operation` 均在历史侧视核验失败。A 输出 `Side view did not prove changed framebuffer pixels on the selected snapshot in 30s`。浏览器原始错误为 `isCurrent is not a function`。A 的核验器升级为等待 E 异步像素证据，并兼容第五轮同步读取。 [0 ms 初录失败](evidence/robot-video-0/capture-01/video.json) · [2,000 ms 初录失败](evidence/robot-video-2000/capture-01/video.json)
- ROS 2 协议首试误传 `--bag-seconds 1`，命令报 `invalid choice: '1' (choose from 5, 30)`。使用入口支持的 `--bag-seconds 5` 后通过。 [原始参数错误](evidence/synthetic-ros/console.log)

个人机使用同一 A 入口读取获准的 Isaac 导出。需实录 640×480 的约 30 秒同起点窗口，核对深度单位、相机内外参、TF、位姿与 RGB 深度时钟，再复跑 0 / 2,000 ms 末块追平、历史操作和恢复实时。GPU 模型推理及 F 的 Vulkan/DLSS 保持独立排期。 [Isaac 入口](RUN.md#同一入口读个人机导出)

[项目保护](evidence/protected.log) · [本轮范围](evidence/files.txt)
