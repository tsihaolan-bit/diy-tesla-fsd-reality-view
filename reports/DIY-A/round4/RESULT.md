# DIY-P0-A-004 · CPU 一键演示与实时会话

Agent A 完成了 B 按时发布、D 增量生成和 E 原生实时绘制的 CPU 链路。30 秒合成档通过三次。E 把 D 已发布的首块绘成可验证三维像素，绘制比末批输入早 **23.00–25.13 秒**。实际 Isaac 的采集和画质留给授权后的个人机测试。

- 任务 v4.0，任务提交 `06752827c68f83cefa0011836efd4bfeecf3689d`，开发基线 `7972ca8fa0aad517ff7b207c0ae0670fc2fb4d46`，成果分支 `exec/diy-a-repro`。 [任务单](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/06752827c68f83cefa0011836efd4bfeecf3689d/tasks/TASK.md)
- 首份 Redwood 交接已推送 `a76186ec7860c16de841eff51c913baefe1cc967`。正式矩阵代码 `1ce384c3cbfc5179bbb053736fd99b7524f96c5c`，每个输入单独建运行目录。 [首份交接](HANDOFF.md) · [复跑与恢复](RUN.md) · [个人机测试交接](PERSONAL.md) · [文件清单](evidence/files.txt)
- 固定 B `da100b3c4061b4b0243e6bc591fb2bfeae9fbf01`，D `685d9c4a5a62f5afe32a7f6100243125cf38eb51`，E `1c03868fcab345db8121c1737a2211e72ec7505f`。实际调用 B `timed_replay`、D `geometry.session`、E `--live-export` 与浏览器事件。 [B 交接](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/da100b3c4061b4b0243e6bc591fb2bfeae9fbf01/reports/DIY-B/round4/HANDOFF.md) · [D 交接](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/685d9c4a5a62f5afe32a7f6100243125cf38eb51/reports/DIY-D/round4/HANDOFF.md) · [E 交接](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/1c03868fcab345db8121c1737a2211e72ec7505f/reports/DIY-E/round4/HANDOFF.md)

## 验收矩阵

| 验收项 | 状态与证据 |
| --- | --- |
| 同一路线 30 秒默认档三次 | PASS · 三次实际首绘均来自 D 第一块，领先末批 23.00–25.13 秒。 [记录](evidence/formal-main/demo.json) |
| 同源旧整段或极限吞吐 | PASS · 两种入口均交出了 22,248 个静态点。极限档首绘在末批后。 [整段](evidence/formal-whole/demo.json) · [极限](evidence/formal-max/demo.json) |
| Redwood 公开室内短片 | PASS · 四帧、首块 13,071 点、最终 16,609 点，比任务参考多 1 点，离线开始至有效首绘 10.82 秒。 [记录](evidence/formal-redwood/demo.json) |
| ROS 2 SQLite 与已转换 episode | PASS · 原包转换 706.769 ms。四帧至有效首绘 7.73 秒。移除录制元数据后墙钟为空，观测清单与正例相同。 [正例](evidence/formal-ros/demo.json) · [负例](evidence/episode-no-wall/demo.json) |
| 320×240 双相机模拟传输故障 | PASS · 31 次投递、30 批实际应用、1 次重复、2 次乱序缓冲。 [记录](evidence/formal-faults/demo.json) |
| 640×480 高档 CPU 压力 | FAIL · 0.018 m，350,000 点上限，D 预算 10 秒。已处理 7 批，D 进程采样峰值 97.23 MiB，退出码 124，原始错误 `D live exceeded 10s. See d_live.log`。 [失败命令与阶段](evidence/formal-high/demo.json) · [D 原始日志](evidence/formal-high/synthetic-01/d_live.log) |
| 640×480 同输入回退 | PASS · 0.12 m，每批最多 15,000 个采样点，累计至多 40,000 体素点。处理 30 批，D 峰值 48.06 MiB，最终 9,999 点。主动舍弃 7,999,136 个超采样预算的测量，画质单独验证。 [回退记录](evidence/formal-fallback/demo.json) |
| 无网缓存复播 | PASS · 固定 E 和 A JS、本地 B/D 资产校验通过，浏览器无外部请求并完成像素及原片复核。篡改私有副本中的深度后，重放在启动浏览器前拒绝该缓存。 [篡改负例](evidence/replay-negative/replay.json) · [复播证据](evidence/offline-check/replay.json) · [浏览器回执](evidence/offline-check/browser.json) |
| KITTI 道路单帧稀疏投影 | PASS · 真实道路数据的标定和稀疏光轴深度诊断。 [数值与 SHA](evidence/road-kitti.json) |
| 连续真实道路或移动机器人建图 | 未测 · 可访问 KITTI 小样缺连续位姿和时间，见数据准入结果。 [访问错误](evidence/road-access.log) |
| 个人机真实 Isaac、Bridge 与画质 | 未测 · 云端完成 CPU 和合成协议，待授权个人机实录。 [测试交接表](PERSONAL.md) |

## 30 秒道路场景合成回归

B 的 64×40 单前视 RGB-D、程序化光轴深度及车体轨迹，名义 10 Hz，共 300 批，保留输入完整规模。D 体素 0.12 m。E 在 D 目录为空时启动并显示等待。B 只在到时后原子发布批次与校验和，D 逐批消费，E 在同一页面显示首块并追至最终快照。首绘必须匹配本次 D 快照及 Spark 的实际变化像素，侧视须有同一快照的另一个实际相机位置。每次同时复核原片 ID、曝光、几何截止以及原片解码后的 RGBA SHA-256。

| 默认档，秒 | 解包 | B 同步 | D 启动至首块 | 开始至 E 首绘 | 首绘领先末批 | 开始至完整几何 | 末批至 E 追平 | 切侧视 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 样本 1 | 0.29 | 1.81 | 0.96 | 10.56 | 25.13 | 36.41 | 10.98 | 10.54 |
| 样本 2 | 0.25 | 2.00 | 0.87 | 12.69 | 23.00 | 37.10 | 10.67 | 5.07 |
| 样本 3 | 0.21 | 1.80 | 0.75 | 10.75 | 24.58 | 35.73 | 12.01 | 4.82 |
| **中位数** | 0.25 | 1.81 | 0.87 | 10.75 | 24.58 | 36.41 | 10.98 | 5.07 |

输入档固定的 `SHA256SUMS` 为 `7c1f7150efe94e89d052e24cba2e2e7d8e2e86b91434c6ef1048f41731939f1d`，暂存观测清单 `034ec71210a5cd790a90c50e4f9fcc550ae03cb5b21f575df90a6e88c66a8f26`，三次最终索引均为 `b1ade44ed9ea2297e841f68a5e8c4cc279f70a273822362001f39060248ba063`。每次最终均为 22,248 个静态点，七个快照。D 进程采样峰值 46.23–48.03 MiB。默认档较低的累积渲染压力对应 800×560 浏览器窗口、DPR 0.55。 [主档计时与事件](evidence/formal-main/demo.json) · [主档阶段 CSV](evidence/formal-main/stages.csv) · [所有输入输出哈希](evidence/output-hashes.json)

**同一输入对照**。原先整段入口先完成 D 后启动 E，离线开始到完整几何 12.36 秒，到首绘 19.31 秒。新入口的离线极限档移除源时间等待，B 实际投递跨度 0.581 秒，开始到完整几何 17.08 秒，到首绘 10.51 秒。此档首绘在末批后 4.86 秒，末批至最终绘制 23.33 秒。两种节奏的排队量与资源不同，离线数字用于该主机的可复跑比较。 [旧整段](evidence/formal-whole/demo.json) · [极限吞吐](evidence/formal-max/demo.json)

## 公开室内、真实道路与合成 ROS 2

- **公开室内**。Open3D 示例来自 Augmented ICL-NUIM living-room1 的公开合成室内 RGB-D。PrimeSense 是标定模型，深度为毫米光轴 Z，位姿为发布的 `odometry.log` 相机到世界。四帧 640×480 以人工 10 Hz 演示时钟播放。第 4 号帧资产由 B 单独放在评测目录，A 只用 00000–00003 的观测。D 以 0.025 m 运行。原始和派生媒体权利未确认，视频留在私有路径。首交接使用的兼容档一度将其性质写作 real，正式 B 档与 A 当前兼容入口均已纠正。 [Open3D 定义和媒体校验](https://github.com/isl-org/Open3D/blob/main/cpp/open3d/data/dataset/SampleRedwoodRGBDImages.cpp) · [原数据说明](https://www.redwood-data.org/indoor/dataset.html)
- **真实道路**。复跑 KITTI Object Detection 第 000008 帧，MMDetection3D 固定样例中的 CAM2 和 HDL-64E 数据及传感器标定。1242×375 图像有 **17,107** 个投影像素有测量、**448,643** 个空像素，遮挡 z-buffer 去掉 102 个同像素较远返回。深度单位为米。媒体条款为 KITTI CC BY-NC-SA 3.0。世界位姿和连续采集时间均缺，整段道路重建未通过数据准入。官方 KITTI Raw S3、官方网站和 TUM RGB-D 的 HEAD 探测在云端代理返回 403。Git 仅提交命令、数值和哈希。 [固定样例的逐文件 SHA 与投影结果](evidence/road-kitti.json) · [访问错误](evidence/road-access.log)
- **ROS 2 协议**。B 用程序合成 RGB-D、静态外参、动态 TF、`/clock` 与序列化 CDR 写 SQLite bag。A 从读入 bag 起测独立转换阶段，再测同步、首块、实际像素、完整场景与尾部追平。`episode.recording` 给出注入的 Unix 起止，**3.000 秒**；源曝光跨度约 0.300 秒。两者分列。映射到云端单调时钟的偏移为空。移除 recorder 元数据的同输入负例保留了观测清单 SHA，录制墙钟字段为 null。 [ROS 协议交付](evidence/formal-ros/demo.json) · [移除元数据负例](evidence/episode-no-wall/demo.json)

## 运行口径、操作视频与保护

私有 Linux x86_64、Intel Xeon Platinum 8573C、5 个可见逻辑 CPU、Python 3.12.14、Chromium 156.0.8078.79 和 SwiftShader 软件 WebGL2。每次新的运行目录、E 进程和 Chromium profile，复用验证过的本地依赖与操作系统页缓存。所有计时用同机 `time.monotonic_ns`。源时间只用来决定回放节奏，B 测自己发布的同机接收时间，E 的主机像素标记是浏览器绘制事件回调到 Python 的时间。末批至追平以最后一个公布的 B 批次到最终几何的有效画面为止。融合和输入并行。视频单独运行。三支视频均已全片解码验证。实时录屏用 A 提交 `0e2c79ca4483c7477a416e1c511856670892946a`。

| 样例 | H.264 时长 | 操作与交付 |
| --- | ---: | --- |
| 30 秒 64×40 合成道路场景 | 53.62 秒 | 实时等待、首块、持续更新、跟随切侧视、暂停历史并恢复。 [MP4](video/turn.mp4) · [SHA 与核验记录](evidence/videos/turn/video.json) |
| Redwood 公开合成室内 | 12.96 秒 | 原片与几何、跟随切侧视及历史。源媒体权利未确认，MP4 只存私有运行目录。 按复跑命令生成 · [SHA 与核验记录](evidence/videos/indoor/video.json) |
| ROS 2 合成协议 | 11.71 秒 | 原片与几何、跟随切侧视及历史。 [MP4](video/ros.mp4) · [SHA 与核验记录](evidence/videos/ros/video.json) |

16 项 A CPU 单元测试通过。冻结底座校验 251 个文件、0 个问题。仅提交 A 专属目录，相邻组仅消费固定提交。Git 源码与程序回归按项目 Apache-2.0，锁定 three.js 与 Spark 使用 MIT。公开视频按各媒体条款处理。 [测试日志](evidence/unit-tests.log) · [保护验证](evidence/scope-validation.log) · [项目许可](../../../LICENSE) · [A 依赖许可](../../../cfsd/repro/NOTICE.md)

真实 Isaac 测试需要个人机录 30 源秒的前向注册 RGB-D 路线，核对 Bridge 话题、模拟时间和实际录制墙钟，再验证首屏、暂停期间的新快照处理、追平、原片对齐、尺度与转弯残影。连续可用的真实道路录制、生产 GPU 或车辆环境均未测试。 [个人机判定和留证位置](PERSONAL.md)
