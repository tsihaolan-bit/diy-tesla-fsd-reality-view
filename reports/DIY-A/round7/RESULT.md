# DIY-P0-A-007 · v7.3 作者原版端到端复现

Agent A，任务发布 `843522775f233a471a2b735c5ac122133e337c56`，审核基线 `676a9931a360d4a5451c441d6aac95606b6ccfe6`，接续成果 `43a6d50a78c69bf6c7a663b714cf000f3e4e101e`，成果分支 `exec/diy-a-repro`。从作者公开仓库独立干净检出 `f85a15bfb09632c1699358f60fde584cc8795bbe`，私有路径 `/workspace/scratch/diy-a-v73/upstream`。命令预检后 `git status --porcelain --untracked-files=all` 为空。运行环境为 Xeon Platinum 8573C、5 个逻辑 CPU、Chromium 156.0.8078.79。检出中原版 `viewer/viewer3d.html` 的 SHA-256 为 `b104cb468ba03c43f84198bccd08ed73796d68791352d127a86b392bb73dbe50`。 [作者源码和原版流程](https://github.com/faceninjahq/diy-tesla-fsd-reality-view/blob/f85a15bfb09632c1699358f60fde584cc8795bbe/REPRODUCE.md)

**Way A 的官方成品录屏阻塞在加载源页面或获取静态包，未产出 MP4。** 当前执行环境保留 `package_managers` 预设，出站域名限制处于 enforced。Cloud Runtime 只针对本任务实例发起的域名放行确认返回 `The confirmation did not complete. No settings changed.`。GitHub 作者仓库可读，Releases 页实测显示 `There aren’t any releases here`。当前录屏脚本实测到冷启动导航错误路径，官方素材到齐后的成功路径待跑。 [作者 Lab](https://faceninja.net/lab/diy-tesla-fsd-reality-view/) · [GitHub Releases](https://github.com/faceninjahq/diy-tesla-fsd-reality-view/releases)

| 阶段 | 实际命令 | 原始错误 |
|---|---|---|
| 打开作者 Lab | `python -B -m cfsd.repro.pittsburgh_capture --entry https://faceninja.net/lab/diy-tesla-fsd-reality-view/ --out <private>/lab-attempt` | `Page.goto: net::ERR_TUNNEL_CONNECTION_FAILED`。 [Chromium 回执](author-evidence/lab-browser.json) |
| 官方静态包与校验 | `curl --head -sS https://huggingface.co/faceninjahq/diy-tesla-fsd-reality-view/resolve/main/diy-tesla-fsd-reality-view-site.zip` 及同目录 `SHA256SUMS.txt` | `curl: (56) CONNECT tunnel failed, response 403`。 [静态包](author-evidence/site-zip.txt) · [校验表](author-evidence/checksums.txt) |
| Way B 原始观测 | `curl --head -sS https://argoverse.s3.amazonaws.com/datasets/av2/sensor/val/04994d08-156c-3018-9717-ba0e29be8153/calibration/intrinsics.feather` | `curl: (56) CONNECT tunnel failed, response 403`。 [官方 S3](author-evidence/av2-calibration.txt) |
| Way B 官方权重 | `curl --head -sS https://huggingface.co/faceninjahq/diy-tesla-fsd-reality-view/resolve/main/diy-tesla-fsd-reality-view-weights.zip` | `curl: (56) CONNECT tunnel failed, response 403`。 [权重包](author-evidence/weights-zip.txt) |
| 原版单场景／训练／fixer 入口 | 私有 Python 执行 `-B run.py av2 --help`、`-B tools/train_gs.py --help`、`-B rt/server.py --help` | 三个进程均在 `import torch` 返回 `ModuleNotFoundError: No module named 'torch'`。`command -v nvidia-smi` 退出 1，`/dev/nvidiactl` 和 `/dev/nvidia0` 不存在。 [融合入口](author-evidence/run-help.log) · [训练入口](author-evidence/train-help.log) · [fixer 入口](author-evidence/fixer-help.log) · [设备](author-evidence/nvidia-device.log) |

**Way B 尚未开始融合和训练。** 所需片段是 Argoverse 2 Sensor `val` 的 Pittsburgh Strip District `04994d08-156c-3018-9717-ba0e29be8153`，官方指南使用七路 ring 相机、标定及自车位姿。作者地图准备使用 Depth Pro 2，浏览器渲染的是训练后的 Gaussian splat 地图。作者 `rt/server.py` 另加 Difix 及 neural fixer，需要支持 CUDA 的机器或 G 的实际交付。该 CPU 环境没有收到 G 的重建场景或操作录像。 [原始路线与权重来源](AUTHOR-RUN.md) · [素材和模型许可](https://github.com/faceninjahq/diy-tesla-fsd-reality-view/blob/f85a15bfb09632c1699358f60fde584cc8795bbe/LICENSES.md)

第一份实录的可接续入口、配置及同镜头动作见 [AUTHOR-RUN.md](AUTHOR-RUN.md)。作者原版、任务分支及共享环境只读取；冻结底座 251 个文件校验无异常。下面保留 v7.0–v7.1 已有交付。

---

# DIY-P0-A-007 · 第七轮验收

Agent A，v7.1，任务发布 `39728ce823283d64929459f126c0ca92ec4adefe`，原 v7.0 发布 `1ba35962d3c35b74d0aa63cb615a79eecab79370`。审核基线 `676a9931a360d4a5451c441d6aac95606b6ccfe6`，成果分支 `exec/diy-a-repro`。云端 Intel Xeon Platinum 8573C、5 个可见逻辑 CPU、Chromium 156.0.8078.79、ANGLE SwiftShader。 [固定输入与复跑](RUN.md) · [首份交接](HANDOFF.md)

## AZIMUT-3 室内实时回归

B `38f209164a8915bd48eae9975c00770b5e985218`、D `97ef3c48cb1cc4dd1a5719993f14bba46d936777`、E `77ef8577551aafff98ece7505a8d54e1e36a2731`。官方 RTAB-Map `demo_mapping_bag.zip` 的 29.987 秒片段，使用 OpenNI 注册 RGB-D、录制内参和车轮里程计与头部 TF。独立 2D LaserScan 没有进入地图。原示例包供本地复跑，媒体再分发许可未明确。归档 SHA-256 `efed08b29c3196e095f5e54d1bb0020c25b7126b2cf5b6c52f4db79d9ac53b8b`，分离后的 observed 清单 `5367977d486ac351f7e0aa64d6baf882482dd498ec98e7114735fb98ba3bee58`，每轮暂存清单 `3cf7d934d6b41144244f23c827d521f421fcf8c4871d8b09df7830678a61c4e9`。 [官方示例发布](https://github.com/introlab/rtabmap_ros/releases/tag/0.23.13)

每轮从输入暂存计墙钟。首绘需 Spark 几何实际读回。D 完成指末批已发布，末帧可交互含末帧读回及切视。末批追平从最后一批可读到末批画面已绘制。历史侧视计从点击到实际像素确认，在上述实时计时结束后执行，随后回到实时末快照。以下数字为秒。

| 单向注入 | 轮 | 首绘 | D 完成 | 末帧可交互 | 末批追平 | 历史侧视 |
|---:|---:|---:|---:|---:|---:|---:|
| 0 ms | 1 | 48.781 | 84.734 | 112.253 | 28.142 | 2.873 |
| 0 ms | 2 | 53.864 | 88.009 | 113.831 | 26.844 | 2.394 |
| 0 ms | 3 | 66.696 | 102.013 | 125.647 | 29.725 | 2.750 |
| 2,000 ms | 1 | 82.818 | 114.573 | 138.718 | 29.795 | 2.988 |
| 2,000 ms | 2 | 71.370 | 116.755 | 145.432 | 46.226 | 2.595 |
| 2,000 ms | 3 | 70.825 | 118.334 | 139.589 | 41.705 | 2.215 |

6/6 收齐并融合 198 批，0 缺批、0 重复、0 乱序。首绘均早于最后一批到达。末帧均实测 `az3-0246`、40,000 点、22,638 个几何变化像素，D Web 索引 SHA-256 `dadc51b5cb0fafad7d57dd8a632d3c61af5efa8528dfc93339c42c326ffde7b5`。三个未注入轮的单向到达中位数为 0.287–0.366 ms，注入轮为 2,001.480–2,003.185 ms。0 ms 首轮结束状态记录一次 `transport_lost: true`，D 已收齐，历史与末帧像素均通过。0 ms 档与首份 KITTI 点投影准备有部分 CPU 重叠，墙钟用于确认回归与量级。 [0 ms 阶段](evidence/azimut-0-stages.csv) · [2000 ms 阶段](evidence/azimut-2000-stages.csv) · [首轮回执](evidence/azimut-0-capture-01.json)

## KITTI Raw 0009 同源对照

德国 Karlsruhe 周边真实道路，固定源 `00bc059cab648642c9862d2070f3069460d6c45e`。使用 CAM02 彩色原片、Velodyne HDL-64E 的稀疏深度、原标定及同编号 OXTS 米制姿态，未做逐点去畸变。四相机、激光与导航记录共有窗 5.155388179 秒。51 个原生 CAM02 曝光用于对照，41 个可入图，10 个留出仅用于对照。源许可 KITTI CC BY-NC-SA 3.0，署名 Geiger 等人。 [B 输入与许可](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/51d306c9edbbcd811ca4d123d21ba2d20f81d299/reports/DIY-B/round7/HANDOFF.md)

首份视频为 51 曝光、原生 1242×375 每栏的原片和 R6 近邻点投影，发布提交 `2455d5213a37438ee046736b6f3f5c85952811d7`。最终矩阵分别使用 R6 bundle 与 E R7 resident，同一 CAM02 光心和标定，四格都载入完整片段的离线成图。R6 地图和 D R7 48k 几何种子的 SPZ 均为 `2360010c5c82a209eb8491a51c1ef109c6930ea07378515ceacf4f23a3b4a3b6`，四格在 10 个采样曝光上的渲染 PNG 逐一同哈希。该轴是同地图对照。D 另发 120k 几何，点预算不同。训练后同预算优化与 G 硬件证据待交。三处原生无损裁切为来车、围墙、道路边界。道路边界处可见路缘接缝，未确认有涂漆标线。 [逐帧 R6 参考](evidence/kitti-point-baseline.json) · [D 已发布的几何与评测](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/51261d456323d3d162f7778b65e21eeb0cfc755d/reports/DIY-D/round7/RESULT.md)

对 E `06f8f31fb73c824fda8b5c2ec05ac6bbbf784895` 单独复跑六地图固定释放。两条路径逐字节校验同一 SPZ 清单，首、末分别 9,974 和 35,000 点。两条路径都通过首尾真实读回，绘制缓冲 1242×375，软件 SwiftShader。以下约 0.97 Hz 是地图释放频率。移动相机的相邻实际渲染间隔另列，24 fps 只用于离线 MP4 编码。两条路径各采 26 个移动帧间隔。

| 路径 | 移动间隔 P50 / P95 | P50 对应绘制帧率 | 地图释放频率 | 实际展示地图 | 末图释放到可见 |
|---|---:|---:|---:|---:|---:|
| bundle | 70 / 4,926 ms | 14.29 fps | 0.967 Hz | 2/6 | 22.498 s |
| resident | 562 / 1,732 ms | 1.78 fps | 0.965 Hz | 2/6 | 14.074 s |

resident 此次较快追平末图，移动中位间隔更长。两路径只画出首尾地图，中间完成版本被更新合并。该画布的 E 结果来自单次独立复跑。 [bundle 事件](evidence/bundle-1242x375.json) · [resident 事件](evidence/resident-1242x375.json)

最终 Spark 画面采样 10 个真实 CAM02 曝光，各臂原生 1242×375。离线截图墙钟 194.992 s，拼版及编码 39.714 s。该过程使用部分并行诊断的 CPU，供复现产物耗时参考。视频 SHA-256 `5ae4c1d6d482953ed5910a111301b7e6de631bd6f62f25afbe071db402f9995c`。实际文件为 `/workspace/scratch/diy-a-round7/road-matrix/same-view-baseline.mp4`，逐臂 PNG 和原生裁切同目录保留。 [四格回执和裁切哈希](evidence/kitti-matrix.json) · [MP4 解码规格](evidence/kitti-matrix-video.json)

## v7.1 侧视归因、修复与回归

KITTI Odometry 04 的 5.207869 秒固定窗口来自第五轮 D `6713726fbb082ab544e92b2d177e1016c53b369d`。51 个左相机和 Velodyne HDL-64 同步曝光，41 个用于历史图，10 个留出。使用 P2/Tr 与官方 odometry 04 参考位姿。A 从固定小镜像复取 105 个文件，索引 SHA-256 `b03787c814552d4cebf7124bdf398f32409e5ea95675ef5316318a523aedb6f7`，生成的首中末交换包与 R5 逐字节一致。数据和衍生图遵循 KITTI CC BY-NC-SA 3.0。 [来源与许可](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/6713726fbb082ab544e92b2d177e1016c53b369d/reports/DIY-D/round5/road/README.md)

单载末图只请求一份静态 SPZ。隐藏自车后仍能看到沿车道的重复白车尾。同期原片只有一辆待检查的白厢车。首中末切图和历史返回只挂一份可见静态图和一个 Spark renderer。早期 E 版本第一次切中和切末的像素与单载不同，复位末图逐字节一致。复验固定 E `f0cd987f984ea52f0b6042cdc6881da372c08243`，在 C 的世界 FLU 机位 eye `[34,-70,15]`、target `[48,0,0.2]`、960×420 下等待排序完成，再抓取原始 framebuffer。每张图保留相机、投影和车体矩阵。D 修复版本 `e42156fbdf9e6289bc2487bb76687cdf4531e3c4`，C 机位发布 `e94f0cc5f4fe2718c94c4ae5f7a692888ca40ee7`，共同机位清单 SHA-256 `7ba7dbd707f2103bebe423cb3861260ccd00b8907b1e06639ee4a75e6c8c95ff`。 [首份同图切换](evidence/kitti04-first-side.json) · [冻结机位](evidence/kitti04-c-camera.json) · [D 车辆分层交付](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/e42156fbdf9e6289bc2487bb76687cdf4531e3c4/reports/DIY-D/round7/side/HANDOFF.md)

| 原始曝光／截止 ns | 原版静态 SPZ | 修复静态 SPZ | 当前车辆 SPZ |
|---|---|---|---|
| `kitti04-000000` / `0` | `69aeddb8a6e673d1b72e02d0cf8b0bab0fb2099af39469f055a26f634bf51405` | `e85aff2043f5c50e40f76567dd913dc363d0319b9cdb894662c025d9f1dddd54` | `fdc98c0cdcfcf8ca3099f709de4d7ee667f22c6696bde619aaeea085efc7d3c8` |
| `kitti04-000025` / `2604383000` | `7634d3f187259fdbd5afd118a40c4b92dd1eafa765aecebdef9b5d3ac92361b1` | `24b731bbc9df0d60bac986677ebf13d0456bc8a2a1ddbd4f1c4b657cdc24ae98` | `535f9992122986e012579d617a7e4c90f227ebc4486ec5f2bafdcf92f7e85188` |
| `kitti04-000050` / `5207869000` | `578b2ad001316aee04e72b3a7c48a673b44348cfc285da2924c6cf3c18e36a60` | `5a8d091f4f8bfe91e74246a211d6b555d72a7bcb00867cc60e6a0194861a4844` | `d9e436e9a01f9c0c38c770c2f921c84c81ca1d62d55164e6c7aef5c2b0fc9904` |

A 用九个带配准激光的参考曝光复跑 E 的量测核对，E 计数工具固定 `db5a4eeeae01849ff69207c891539bc8dbe88d66`。旧车尾候选与当前车尾分离超过 3 m，且较晚真值射线在同像素测得深度比旧车尾远 1.25 m 以上。以下为 22 cm 半径内的实测点支持，覆盖 C 封存的车尾及背景区域。 [逐曝光计数、哈希与分母](evidence/kitti04-measured-support.json) · [独立 B 的时间和位姿核对](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/68b23f033cb7a7f611b20634dc1c7fb1477e5c50/reports/DIY-B/round7/SIDE.md)

| 验收量 | 首图 | 中图 | 末图 |
|---|---:|---:|---:|
| 历史腾空点的静态支持，修复前 → 修复后 | 无历史 | 207 → 12，207 个量测点 | 244 → 12，406 个量测点 |
| 当前车尾，旧静态 → 新当帧层 | 287 → 287 | 294 → 294 | 326 → 326 |
| 车道原静态 → 修复静态 | 934 → 934 | 934 → 934 | 928 → 928 |
| 围墙/栅栏混合区原静态 → 修复静态 | 681 → 681 | 0 → 0 | 103 → 196 |

云端样例确认地图残影，修复显著压低该残影，仍有 12 个符合当前口径的静态残留。当前厢车由当前量测单独提供，渲染的自车模型另存作对照。首图的 143 个路边停放车辆量测支持全部保留。中图的围墙框两版均缺已知静态覆盖。该组区域指标代表固定场景与视角，跨场景泛化待验证。

### 同机位画面与末图回归

KITTI 04 共检查 8 组固定姿态的前后帧，另核对 12 组移动角度的相机、投影和曝光。D 的分层回退以同一 bundle 原子切换一份静态和一份当帧物体。三份 KITTI 04 的当帧点数为 365、347、394。末图的当前厢车在 C 的远侧视中贡献 4,721 个变化像素，原生较近侧视中贡献 1,131 个变化像素，均已单独读回。修复版单载对顺序切换、历史和末帧返回合计五组，色值差超过 2 的像素数均为 0。C 固定机位的原版常驻对照仍有少量像素差，最多 2,464/403,200，同时只挂一份静态地图。

Raw 0009 使用 B `38f209164a8915bd48eae9975c00770b5e985218` 的 41 个固定批和同一 D 修复提交。48k 入口复建数组摘要为 `104b9c90b1e26f6777a0ba663c830152975e4cde15ef6b1c36fbe58bc357a45a`。三份原版和修复后静态 SPZ 字节一致，末图额外画出 62 个当帧车辆点，SHA-256 `f16d6be47bf1b85fbbd8f2c98932caedaaa5c58edb10da0096c7f9847be3461a`。末图原生 1242×375 的独立当前层带来 452 个变化像素。末图历史返回与单载的同姿态对照在同一判据下为 0。两个道路的实况输入与缩窗分别保留。 [Raw 0009 修复前](evidence/kitti0009-side-before.json) · [Raw 0009 修复后](evidence/kitti0009-side-after.json)

两条完整回归短片在 12 fps 编码下，PTS 0–107 连续。各含 96 个定格帧和 12 个持续变换姿态的帧，后 12 张的解码画面哈希各异。定格处保留原曝光和几何 SHA 标记。主对照为 `ghost-04-close-after/side-regression.mp4`（原生较近侧视），完整锁定旋转及回放为 `ghost-04-repaired/side-regression.mp4`，Raw 0009 为 `ghost-0009-final/side-regression.mp4`。四格无损层图 `kitti04-ghost-and-current.png` 分别展示单地图残影、修复及当帧图层、同期实拍和当前车辆独立层。以上均位于 `/workspace/scratch/diy-a-round7`，许可按 KITTI 保存。 [两段视频与独立图层校验](evidence/side-verification.json) · [近侧视无损回执](evidence/kitti04-native-after.json) · [C 机位修复后回执](evidence/kitti04-c-lock-after.json)

### 失败与复跑

| 失败的调用 | 原始诊断 | 复跑处理 |
|---|---|---|
| `python -B -m cfsd.repro.road_ghost --checkpoints "$r/k04" --viewer "$r/E7" --package "$r/vendor" --out "$r/ghost-04-baseline"` | `ValueError: Unexpected side geometry or vehicle at single-0`，`activeSplats: 0` | 等待 Spark 排序并确认可见点后再读回。 [原始错误](evidence/kitti04-warmup-retry.log) |
| `ffmpeg … -framerate 12 -i "$r/ghost-0009-base/movie/%04d.png" -c:v libx264 -pix_fmt yuv420p …` | `height not divisible by 2 (2484x427)`，退出 187 | 编码画布底部补一行；原生 1242×375 的读回 PNG 未缩放。 [原始错误](evidence/kitti0009-odd-height.log) |
| `python -B -m cfsd.repro.road_ghost … --replacement "$r/k04-fixed" --before "$r/ghost-04-locked" --out "$r/ghost-04-fixed"` | `ValueError: Unexpected side geometry or vehicle at single-0`，总 `activeSplats: 14675` | 原版 Viewer 的动态申请缓存为 2,048，实际当帧为 365。改为校验显示映射、解码点数和当前层像素。 [原始错误](evidence/kitti04-current-capacity-retry.log) |

G 的原例仍缺源片段、SPZ 指纹、相机及硬件录像，未对其重影、录像节奏或 RTX 4090 渲染下结论。道路修复以两个短窗为限，30 秒的实时结果来自独立室内机器人录制。训练后同预算 3DGS、带权重第三方视频与同机软硬件结果未验。

### 审核范围

18 个既有复现测试通过。冻结校验覆盖 251 个文件，0 问题。远端 main 为 `f85a15bfb09632c1699358f60fde584cc8795bbe`。原 Rig loader、Web exporter、trainer、Viewer 的 Git blob 分别为 `5fc6485d8211aeb688693899521433f8b022fe3e`、`d9149d98eea82f4ed431038cb534d2be1e04eefe`、`46d735e95bad2949cb0523881f6a7a48750489b4`、`f3924b9fa768863b323ec1dd9f63e0146ff109e2`。读取的 Challenger_localVLM、localplanner、StreetNVS 与原 NVS-A 检出均为干净，SHA 按顺序为 `51e79aa6a22c41a235eb5aaa765491e65f0dc685`、`0e1fd0fff12f9fff7d55b174efd88a19e0cb7487`、`fd002eafa62589bd84d44f87e4fc8461fcec3354`、`ba25930562984e1fb95b7aada60d74195d357267`。使用已有私有 CPU Python、浏览器及离线依赖。全轮 Git 差异限定两个 A 授权目录，0 删除、0 合并。 [完整文件范围](evidence/files.tsv)
