# D · 保覆盖地图的逐曝光车辆轨迹

任务 `a90edf6`。主 F 在原有数据上用更新的 [Coverage-KITTI.cmd 下载包](coverage/KITTI-coverage.zip) 执行之前的同一条命令。独立输出的 `scene/timeline.json` 通过 `motionTracks` 指向 `motion-tracks.json`。E 可在绑定场景时直接使用。静态地图和 checkpoint 沿用原数据。

轨迹文件沿用 DIY 的 `types/tracks/frames`。每个曝光的秒数见 `times[i]`，与时间线一一对应；每辆车用 `[id,x,y,z_bottom,yaw]` 表示，位置为世界 FLU 米制坐标中的底面中心，局部 X 沿车身长度，yaw 是绕世界 +Z 轴的弧度。导出器只记录当帧有观测支撑、通过连续性和唯一归属判断并实际用于物体层的 ID。未确认的车辆保留本帧点，姿态列表留空。原始序列缺当前物体层时清空该引用。网页模板车的 `tracks` 字段保持原语义。

CPU 端已执行导出路径的小型运动序列，包含跟踪建立、曝光缺失、旧层重复引用和重新建立过程；本版 51 帧实际轨迹数量与 5070 Ti 效果以主 F 本机产物为准。

# Agent D · 训练后画面缺失与严重拖影

已从 F 的同机位实机录像复现 2.500 秒路面缺失，并交付直接复用 sky-fix 与第 1,500 步 checkpoint 的保覆盖导出。CPU 回归中 23,303 个静态点全部保留，2,815 点外观更新。修复后实机录制入口已随包提供。[下载可运行包](coverage/KITTI-coverage.zip) · [原片对照、复跑命令与未测项](coverage/RESULT.md)

# Agent D · v7.9 追加 · 修复当前 KITTI 成片

F 已发布 KITTI 0009 的正常速度实机对照。D 核对完整 29 帧，2.500 秒同机位的浅色区域计数减少 96.67%。D 的分层和几何修复包已跑通 51 帧 CPU 导出及 E 原生工程打包。[播放实机对照 MP4](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@9769dc1ae1ffabd5c80075d0e68ffc107c5e0777/reports/DIY-F/round7/media/KITTI-0009-sky-repair-1x.mp4) · [运行包](film-fix/KITTI-film-fix.zip) · [命令、数据和未测项](film-fix/RESULT.md)

# Agent D · v7.9 · 训练 F 的 KITTI 0009 地图

**D 的 CPU 适配已交，当前真实地图训练 0 步。** F 在 Windows 5070 Ti 上可用一条命令完成训练、断点接续、导出和打开 Viewer。入口固定到 F 的 51 组场景，成功后写入独立目录 `f-private/kitti-v79/site/trained/`，实测步数和哈希在 `site/result.json`。[训练命令和下载](kitti51/HANDOFF.md) · [播放现有的训练前实机视频](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@90ef890427d2366f98d8a5b47bcc12a159f2c985/reports/DIY-F/round7/media/KITTI-0009-SRQ.mp4)

任务提交 `4b2e1570a73bf2fc59357f2eb0fd5a11b9116d25`，基线 `97ef3c48cb1cc4dd1a5719993f14bba46d936777`，分支 `exec/diy-d-geometry`。在 D `6865c3d` 和 F `e251306` 上接续。原版训练器采用 F 的 1,500 步、120,000 点预算、0 轮 Difix。D 已核对双目 102 张曝光、51 个机位、断点恢复和带物体的场景导出；首次 gsplat 正反向和整次真实训练待 F 的 Windows CUDA 环境执行。[实测范围、环境与阻塞](kitti51/HANDOFF.md)

---

# Agent D · DIY-P0-D-007 v7.6 · KITTI Raw 0009

给 F 的首交提交为 `4d9b287ee23a08561d85f5dc3312e82e33bf74a1`。使用 Windows 主机的 WSL2 私有环境，依次运行 `bash "$D" prepare`、`bash "$D" fuse` 和 `bash "$D" serve`。首个质量地图的约定路径为 `$WORK/site/scenes/fused/static.spz`（训练 0 步）；训练与车辆核验完成后为 `$WORK/site/scenes/trained/static.spz`。两个目录使用相同的 2.0 秒跟车、侧视预设。下载与依赖、B 的两个 Rig、上传第一张图时应保存的文件及 DLSS 对照条件见 [F 交接与复跑命令](kitti0009/HANDOFF.md)。

| D 实测 | 结果 |
|---|---|
| 上游与输入 | 干净上游 `f85a15bfb09632c1699358f60fde584cc8795bbe`，B `68b23f033cb7a7f611b20634dc1c7fb1477e5c50`，41 次 CAM02 曝光、1242×375，OXTS 位姿。observed 及两种 Rig 的逐文件校验通过。 |
| B 的实测深度到原版 Viewer | CPU 融合 262,866 个点，导出 48,000 个 splat；SPZ SHA-256 为 `602edbab4749bfe0bd488394bf2aa2fc80fe655663be46a7e79f81e26176f5af`，与 B 记录相同。41 张前视照片，动态文件 0，训练 0 步。两个机位实测均载入 48,000 点、自车 GLB 与前视照片，Viewer 错误列表为空。 |
| 5070 Ti 质量图、训练、DLSS | D 的全新质量缓存实际启动了 `bash "$D" fuse`，在 `rv/depth.py:29` 构造 DepthEngine 时退出：`ModuleNotFoundError: No module named 'depth_pro_2'`。D 为纯 CPU，模型深度、YOLO、质量融合、训练、车辆核验、显存与同图 SR 帧时间均待 F 实测。 |

[2.0 秒跟车样图](kitti0009/velodyne-tesla.jpg) · [2.0 秒侧视样图](kitti0009/velodyne-side.jpg) · [实测输入、输出、样图哈希及磁盘字节数](kitti0009/cpu-evidence.json)

本次任务单 `05487ed0ed0acdde752bddb27d0d01e8cee50f4e`，审核基线 `97ef3c48cb1cc4dd1a5719993f14bba46d936777`，成果分支 `exec/diy-d-geometry`。作者提交的 75 个文件逐项比较，Git 对象及模式全部一致。冻结项目 HEAD 和工作树状态见实测记录。以下保留此前各版本报告。

---

# Agent D · DIY-P0-D-007 v7.3 · Pittsburgh 作者原版复现

**交付状态：第一段实际操作录像尚未生成，同镜头重建录像待测。** 作者 Lab 已确认 Pittsburgh 的原版 Viewer 入口。本机获取场景 timeline.json 时 HTTP 403，官方静态包未挂载；仅能读取页面介绍。A 在 `43a6d50` 的原版录像使用合成街道，不能用于这次 Pittsburgh 验收。[直接打开作者场景](https://lab-3d.faceninja.net/diy-tesla-fsd-reality-view/v1/viewer3d.html?d=scenes/pittsburgh)

任务提交 `ced86e8beab9ffba85d3e6239000797212e13cee`，审核基线 `97ef3c48cb1cc4dd1a5719993f14bba46d936777`，成果分支 `exec/diy-d-geometry`。独立检出作者 `f85a15bfb09632c1699358f60fde584cc8795bbe`，检查前后 git status 均干净。远端随后发布 v7.4（`a2d5fdf837df5eb3e0e6433e2d89414741ca97d3`），本机首测和 GPU 改派 F；以下按请求保留 v7.3 验收口径，命令可由 F 接续。

- **可立即使用**：[Way A 录屏与 Way B 原生命令](original/WAY-B.md)及[双遍共用录屏程序](original/record.py)。成品与重建均使用同一 log、原版全量 Viewer、1280×720、8.0 秒跟车及俯视。录屏程序和两遍实景操作尚未端到端验证。
- **D 的 CPU 实测**：4 个官方 shell 脚本通过语法检查，7 个原生 CLI 成功输出帮助；PyTorch 2.6.0+cpu，CUDA 设备 0。确认计划启用的深度、两种分割、逐帧对象、融合、训练、车辆核验、清理、导出和 fixer 条件。实际运行的重建阶段为 0。[命令、原始错误、源码哈希](original/cpu-check.txt)
- **当前输入缺口**：正式静态包和官方校验清单可解除 Way A 阻塞。Way B 缺同一段 AV2 原始观测、官方权重和 GPU 执行记录。两段视频、同镜头快照及相应哈希均待实测。

v7.1 自研成果冻结于 `fe2ed94e129497a0bca445f1fb86dced91586782`。以下保留历史记录。

---

# Agent D · DIY-P0-D-007 v7.1 · 侧视车辆重影

第七轮 v7.1 指定任务提交 `b56233af3fb1c07306b0fcc87d34309f6e9d8422`，审核基线 `97ef3c48cb1cc4dd1a5719993f14bba46d936777`，成果分支 `exec/diy-d-geometry`。在 v7.0 最终成果 `51261d456323d3d162f7778b65e21eeb0cfc755d` 上追加，首份可运行修复为 `e42156fbdf9e6289bc2487bb76687cdf4531e3c4`。本节报告云端 KITTI 04 代理样例，G 原截图的源片段、快照哈希和相机矩阵尚未取得。

**结论。** 只载入一份第五轮末帧 static.spz，即可复现沿车道排列的旧车尾。按 C 固定的区域及 E 的后续激光射线验证，末帧 406 个已腾空位置中仍获地图支持的数量由 **244 降至 12**。同一曝光的当前车尾独立图层保留 **326/326**，车道保留 **928/928**。仍有 12 处得到静态邻点支持，尚未达到零残留。源曝光保持原样。[同姿态前后图](side/same-camera.png) · [首中末修复地图](side/kitti04-web.zip) · [原始地图](../round5/road/checkpoints.zip) · [完整复跑命令](side/REPLAY.md)

### 固定同一 SPZ、时间和相机

C 的世界 FLU 相机为 eye [34, −70, 15]、target [48, 0, 0.2]，画布 960×420。D 实际使用 C `e94f0cc5f4fe2718c94c4ae5f7a692888ca40ee7` 的区域、相机与快照锁，以及 E `db5a4eeeae01849ff69207c891539bc8dbe88d66` 的实际 framebuffer 读回。每次核验 PNG、静态 SPZ 的响应体、源曝光、相机矩阵、投影矩阵和可见节点。下表的文件哈希为 SHA-256 前 12 位，完整 64 位值及原片 SHA 在审计中。[首中末完整指纹](side/audit.json) · [加载前审计](side/locked-before.json) · [修复后审计](side/locked-after.json)

| KITTI 04 源曝光 | 截止 ns | 原静态 SPZ | 修复静态 SPZ | 当前车辆 SPZ | 静态点，前 → 后 | 当前点 |
|---|---:|---|---|---|---:|---:|
| kitti04-000000 | 0 | `69aeddb8a6e6` | `e85aff2043f5` | `fdc98c0cdcfc` | 12,910 → 12,627 | 365 |
| kitti04-000025 | 2604383000 | `7634d3f18725` | `24b731bbc9df` | `535f99921229` | 120,000 → 120,000 | 347 |
| kitti04-000050 | 5207869000 | `578b2ad00131` | `5a8d091f4f8b` | `d9e436e9a01f` | 120,000 → 120,000 | 394 |

**地图与车辆。** 同步彩色左相机、Velodyne HDL-64 和 KITTI 04 参考位姿将前车回波投到米制世界。首至末白色厢车回波中位位置的前向分量从 21.91 m 移至 88.82 m。原增量器把每一帧的全部回波加入静态体素。新开关接受与 RGB 曝光、尺寸和 SHA 绑定的部分车辆掩码。KITTI 04 用人工核过的前车图像框和每帧稀疏激光种子深度，只把落在该车表面深度带内的测量送入当前 objects SPZ；静态体素继续积累其余测量。当前层只取该曝光，历史已发布快照仍绑定其原时间。这个参考轨迹只覆盖指定车辆，迁移到其他路段需要新的车辆支持区域。关闭 `--split-lead-vehicle` 可复现第五轮原始 ZIP，SHA-256 为 `bd3ef2cd58d859b4f0bdb11fef999945b8cc4f02bcdabd5c309ffbb5f87fab88`。[首次交接与开关](side/HANDOFF.md)

| 固定测量检查 | 首帧 | 中帧 | 末帧 |
|---|---:|---:|---:|
| 已腾空车尾位置仍获静态支持，前 → 后 | 无历史样本 | 207 → 12，分母 207 | 244 → 12，分母 406 |
| 当前车尾在独立物体层内 | 287/287 | 294/294 | 326/326 |
| 车道控制点，前 → 后 | 934 → 934 | 934 → 934 | 928 → 928 |
| 墙／栅栏混合区域，前 → 后 | 681 → 681 | 0 → 0，分母 905 | 103 → 196，分母 847 |

已腾空位置距当前车表面超过 3 m，有后续实测射线看到旧位置后方超过 1.25 m，以 22 cm 邻域判断支持。首帧停车场候选车区的 143/143 个点前后均保留；中帧墙或栅栏原有覆盖缺口仍在。D 另用 18 cm 邻域、相隔 5 m 的历史曝光、独立解码的 SPZ 复查，末帧旧车匹配 1,777 → 57，当前源测量 394/394 命中当前图层。两组阈值、分母不同。[E 原版](side/E-controls-original.json) · [E 修复后](side/E-controls-fixed.json) · [当前物体读回](side/current-and-video.json) · [独立点云投影](side/kitti04-side.png)

**显示与录像归因。** 固定末帧的新页面只请求 1 份静态 SPZ。原版单载、连续切到末帧、历史返回实时三张图逐像素一致，均只有一个可见静态 mesh 和一个 Spark renderer。修复后均有一个静态和一个动态图层。当前 SPZ 解码为 394 点，Viewer 为动态层分配 2,048 个槽位。既有第五轮 GIF 解出 9 个不同 RGBA 哈希，每张有意停留 650 ms；旧车尾已经存在于单张图和独立点云中。G 的录像 PTS 和画面来源仍待核实。[三种加载方式及差异](side/comparison.json) · [原版单载](side/before/single-last.png) · [修复后单载](side/after/single-last.png)

**给 E 的最小复例。** 使用修复后的同一末帧、同一原片和上述 960×420 的世界相机。首次顺序切入与新开单载有 **5,903/403,200** 个像素不同，平均每通道差 0.220/255，1,017 个像素至少一通道差超过 16。恢复实时后和单载的差为 0。两次均只有一份可见静态 mesh、一份当前动态 mesh，源身份和矩阵一致。首次切换的像素差原因未确定；当前证据没有显示多挂了一份静态地图或源曝光重复。可用同一交接包和 E 的固定服务重放。[连续切入](side/after/switch-last.png) · [历史返回实时](side/after/resumed-last.png) · [逐次矩阵与挂载记录](side/locked-after.json)

**覆盖和耗时。** KITTI 04 末帧的纯几何侧视支持像素从 9,661 增至 10,422（950×400 点投影），与整段车辆轨迹至少相距 1 m 的背景源回波命中从 15,554 增至 16,018，分母 19,429。静态预算仍为 120,000 点，末帧静态文件由 898,835 增至 903,197 字节，另有当前车 2,724 字节。使用同一小片段缓存和私有 CPU 顺序完整运行，41 批处理及首次交接流程为 17.69 / 17.23 s；单次墙钟受机器负载影响。源图上可见的车辆表面有实测支持，车辆背面和未知区域仍保持稀疏。[分阶段计时及覆盖](side/audit.json)

### KITTI Raw 0009、训练和回归

使用第六轮已封存的 CAM02 观测。在 17 个建图曝光独立标出一辆接近的白车，取框内与激光深度一致的表面。最早几个框的激光种子不足时跳过分层。末帧 155 个候选回波经原有 7,000 样本预算保留 62 个当前点，139/155 个原始测量在当前点的 18 cm 内。4.8 万档末帧静态 SPZ SHA 与 v7.0 完全一致，背景命中维持 8,661；12 万档静态 SHA 由 `9f408d6a482e…` 变为 `721a584a02d1…`，目标当前表面在静态层由 67 处降至 0，背景维持 13,354。在所查 121 个旧位置上，这两档的原地图本已是 0 命中，因此此段没有测到旧车影进一步减少。9 个 CAM03 留出视角的高预算激光支持数 34,871 → 34,864；帧 34 蓝车及细杆区域的深度 MAE 维持 6.09 和 8.21 m。[4.8 万档](side/raw09-fixed.json) · [12 万档](side/raw09-high.json) · [留出结果](side/raw09-heldout.json)

离线训练输入复用 41 个 CAM02 建图曝光，种子只取过滤后的静态层，当前物体与训练包分开。除原版 SegFormer 的遮罩外，审核框在 621×188 训练平面再覆盖 4,296 个“像素×曝光”，其中 3,922 个属于梯度帧。这个保守矩形可能同时排除局部背景；不会涂改原片。两档输入 SHA、17 个框和 CPU 缩放检查均已封存。实际 4090 训练、训练后侧视、显存与 G 截图原例未测。[训练输入与遮罩](side/input-high.json) · [逐曝光记录](side/raw09-track.json) · [G 命令](side/REPLAY.md)

再次运行 30 秒室内 AZIMUT 输入，在 0 / 2,000 ms 单向延迟下，从开始回放至浏览器证明末帧可见分别为 48.56 / 47.61 秒。两次均读到 az3-0246，8,979 个可见几何变化像素。历史 491 个文件与 v7.0 对应档相同。18 项几何测试通过，含新增的掩码曝光、哈希重试和奇数高度训练框回归。[显示计时](side/display.json) · [0 ms 历史](side/history-0.json) · [2,000 ms 历史](side/history-2000.json)

测试探针最初向新页面提供了完整索引，实际预取了首份静态图，严格单载断言返回 `AssertionError: 2 !== 1`。最终单载路径只给当前截止的索引，并核对真正收到的 HTTP 响应。早期与页面并行读取同一 WebGL 上下文还返回过 `Error: side view has no confirmed splats`。上表采用 E 正式的等待排序并读 framebuffer 的接口，原始未完成的试验未计入成功。报告及代码均在 D 专属目录，基线、冻结项目与共享环境沿用下文记录。本轮结束核对时，远端 taskD 已另行发布 v7.3；此处固定报告用户指定的 v7.1。

---

# Agent D · DIY-P0-D-007 v7.0

已交付可直接读取的两档纯几何地图、隔离的 CAM02 训练输入和 G 的限时 4090 命令。KITTI 0009 的 9 个真实 CAM03 留出视角上，抬高点预算使激光有效像素覆盖从 **9.47% 升至 20.81%**。在两档共同覆盖的 15,394 个像素上，深度 MAE 从 **2.848 m 降至 2.733 m**。前车区域仍有较大误差。云端完成纯几何、相机、导出与回放验收；正式训练和硬件渲染由 G 回填。[几何与训练交接](HANDOFF.md) · [逐项实测](measurements.json)

| 固定版本 | SHA |
|---|---|
| 任务 taskD | `5a179700b785ddb30595b23665d8dcf19edd2e12` |
| 开发基线，D 的 R6 截止地图 | `97ef3c48cb1cc4dd1a5719993f14bba46d936777` |
| 首次可跑交接，exec/diy-d-geometry | `9a07e49876101cbbf52f2f5ef5182085baa70940` |
| D 完整评测、双目位姿与四组比较程序 | `c1278eaba2a9e7d1c60f098c93e53b5ca495fa88` |
| B 的 R6 片段、B 的 R7 首份训练 rig、B 的 R7 双目交接 | `38f209164a8915bd48eae9975c00770b5e985218`、`277165c0db827162254a55847ad48a4a0cadc31e`、`51d306c9edbbcd811ca4d123d21ba2d20f81d299` |
| C 的第七轮同视角相机计算、CAM03 短片和真值摘要 | `3a19fa92acd12dbf584ec8e43d0ffe98d0d92e94` |

### 可直接使用与复跑

两份纯几何发布目录各含 static.spz 与 41 帧 timeline.json，可供同视角比较。已从固定镜像新下载小片段运行整条命令，也用现成的 B observed 再运行一次。两次的输入收据、SPZ、时间线与首次交接逐字节相同。只需渲染已有地图时可以跳过建图。[48,000 点目录](geometry-fixed/) · [120,000 点目录](geometry-high/) · [KITTI 许可及署名](KITTI-NOTICE.txt)

在 D 检出根目录，使用全新私有输出目录。几何需 Python、NumPy、Pillow。交叉评测另用本地已有 CPU PyTorch 2.6.0+cpu、OpenCV 5.1.0 和 PyAV 19.0.2。两条脚本按固定 SHA 取 B、C 的只读代码。

```bash
bash cfsd/geometry/round7_prepare.sh /tmp/d7-input
bash cfsd/geometry/round7_verify.sh /tmp/d7-qa /tmp/d7-input/kitti /tmp/d7-input
(cd reports/DIY-D/round7 && sha256sum -c SHA256SUMS)
```

实时地图在 `cutoff-r6/live`，以传感器就绪时刻绑定首、中、末快照 s00000、s00020、s00040。离线包在 `offline-fixed` 和 `offline-high`。每个离线包的静态点都汇集了完整的 41 次建图曝光，早期评测视角可以看到后段观测带来的信息。离线命令没有发布进入实时会话的入口。

### 米制轨迹、输入隔离与原版训练器

真实道路来自 KITTI Raw 2011_09_26_drive_0009_sync，四相机、Velodyne 和 OXTS 共有窗 5.155388179 s。建图只取 CAM02 的 41 次原始曝光及配准的 HDL-64E 稀疏光轴深度，坐标为首个 OXTS 的米制 FLU；采用同索引 OXTS，未做曝光插值或逐点去畸变。两档均为每帧最多 7,000 个测量、7.5 cm 体素、同一融合和逐出规则，仅改变体素容量。较大容量保留更多历史点，融合与逐出使两档不保证逐点嵌套。静态层缺逐物体轨迹标注，可包含运动车辆残影。

B 建图目录索引为 `d6c0684354e2ee4b7bb3bb1a64e1a870dec5383997e394a2f90d52758d49cfba`。D 实跑 B 的 R7 训练包并验证全部文件，索引为 `1271eccfdeffd3af9a353c37389162560dd0525d00c79cfcde62b4c008200bd1`。两组 41 张 PNG、时刻、相机安装外参和米制轨迹完全匹配。D 将 B 的整数像素中心换为光栅器边缘坐标，在主点两轴各加 0.5。原版 load_rig 与训练器 inv_T 对 9,053 个激光深度样本的最大像素误差为 0.00002464 px，最大光轴深度差 0.00000471 m；这是坐标链一致性检验，无独立轨迹真值。[逐帧原片 SHA](input-fixed.json) · [B 官方训练交接](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/277165c0db827162254a55847ad48a4a0cadc31e/reports/DIY-B/round7/HANDOFF.md)

R6 快照时间线只含当前帧，静态包只有 xyz、rgb、w、sigma。独立训练包补入完整 41 帧位姿和 voxel=0.075 m。原版 load_views 在 CPU 实际读出 41 张 621×188 图；原版 ego_masks 在此分辨率投影出 23,272 个自车遮罩像素。路面高度由同期近车激光回波的世界 Z 低分位估计。训练包共 35,940,778 / 37,892,348 字节，含原片。训练机只需对应 offline 包和代码。时间留出、CAM03、其深度及裁切区域都在封存训练包后独立评测。[相机与导出实测](probe.json)

| 离线预算 | 初始化 NPZ 字节 | 纯几何 SPZ 字节 | SPZ SHA-256 |
|---|---:|---:|---|
| 48,000 | 913,228 | 383,195 | `2360010c5c82a209eb8491a51c1ef109c6930ea07378515ceacf4f23a3b4a3b6` |
| 120,000 | 2,281,228 | 966,758 | `9f408d6a482e2beb9f006a237462c761739efcdfaea5365d5e11a2c5985454f3` |

原版 tools/export_web3d.py 的 trained 分支已在 CPU 实跑。给 3 个已知位置设置不同三轴尺度、四元数和 opacity，经原版裁剪、Morton 重排、SPZ 编码后，按解码位置逐点对应。最大尺度相对误差 2.913%，四元数 xyz 分量误差 0.003922，opacity 误差 0.001569，均在编码量化范围内。这 3 点只用于格式验收。真实训练后 NPZ、经尺度／自车走廊裁剪的 SPZ 大小和最终点数待 G 实测。[探针结果](probe.json) · [两档完整输入输出指纹](input-high.json)

### 同视角纯几何结果

B 的 R6 时间留出索引为 `f5bae12c617ef7e9d64142a470ebad7d54cfba3fc9a8998f60bd7d78dd5cbdea`。D 调用 C 固定的第七轮相机计算，使用相同的 CAM03 短片时刻 4、9、14、19、24、29、34、39、44。9 张右原片逐一匹配 B 和 C 的 SHA，各帧右侧投影深度也匹配 C。D 另实跑 B 的姿态专用入口，复现 41 个查询、39 个严格窗内的同期建图编号，索引为 `6ae0860530f92bd9ed9688ae8159c70de25e90cd256b9a91361c55d27e57c8c8`。这 39 个编号和 9 个时间留出用途不同。[B 运行结果](b-targets.json) · [C 固定的短片](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/3a19fa92acd12dbf584ec8e43d0ffe98d0d92e94/reports/DIY-C/round7/HANDOFF.md)

CPU 采用一像素最近点 Z-buffer，以原始米制点和颜色投影，不填洞。覆盖率分母是目标帧有激光深度的像素。共同支持指两档都有投影且有真值。RGB 误差是每通道 0–255 绝对误差；深度是沿相机光轴的米。不同支持集上的 MAE 受可见像素组成影响。

| 目标 | 激光有效像素 | 支持像素，48k → 120k | 覆盖率 | 各自支持深度 MAE，m | 共同支持深度 MAE，m | 共同支持 RGB MAE |
|---|---:|---:|---:|---:|---:|---:|
| CAM02，10 帧 | 184,133 | 16,437 → 36,093 | 8.93% → 19.60% | 2.674 → 2.813 | 2.724 → 2.617 | 36.53 → 35.08 |
| CAM03，9 帧 | 167,557 | 15,868 → 34,871 | 9.47% → 20.81% | 2.797 → 2.935 | 2.848 → 2.733 | 37.51 → 35.98 |

**前车与细杆。** CAM02 留出帧 34 手工标记右前方蓝色车与路边细杆的同视角矩形。车辆区域中，预测比真值近超过 1 m 的比例在各自有效投影中从 7.24% 增至 13.27%，深度 MAE 从 5.35 增至 6.09 m；这是前景残影的代理量，区域包含背景，缺乏运动标注。细杆区域的 93 个激光有效像素仅支持 20 → 31 个，深度 MAE 为 10.14 → 8.21 m，仍有明显空洞。结果限此单帧区域，不能据此断言训练已去鬼影或恢复细结构。[同视角局部图，黑色为投影空洞](frame34-rois.png) · [区域、目标与像素计数](measurements.json)

### 时延与截止地图回归

重新运行 R6 私有 CPU Chromium 软件 WebGL 回放，使用 A `7a0fb763211df4ecdb57269798989a75377a6771`、B `38f209164a8915bd48eae9975c00770b5e985218` 与 E `77ef8577551aafff98ece7505a8d54e1e36a2731`。使用既有 AZIMUT 室内机器人 30 秒输入，和 5.155 秒 KITTI 真实道路分别报告。两次零交互到达实际原片 az3-0246，末帧几何读回均有 8,979 个变化像素，原片 RGBA 哈希相同。每档本轮各跑一次；该时延包含软件渲染和 CPU 争用。

| 单向注入延迟 | B 开始回放到末帧可见 | D 末批清空 | D 最后确认到浏览器可见 |
|---|---:|---:|---:|
| 0 ms | 46.368 s | 0.280 s | 16.094 s |
| 2,000 ms | 42.449 s | 0.239 s | 10.214 s |

0 ms 回放的 491 个历史发布文件与 R6 固定基线相同；2,000 ms 同样逐一通过，两次树摘要相同。KITTI 新复跑的 149 个历史文件也匹配原发布。30 秒采集完成后还有显示尾延迟。[浏览器证据](display.json) · [0 ms 历史](history-0.json) · [2,000 ms 历史](history-2000.json) · [KITTI 历史](history-kitti.json)

```bash
# AZ 指向 B 的 30 秒 AZIMUT observed；JS 指向 A 的私有离线 node_modules。
for delay in 0 2000; do
  bash cfsd/geometry/round6_browser.sh "$AZ" "/tmp/d7-browser-$delay" "$JS" "$delay" || exit 1
done
python -Bm cfsd.geometry.tests.round6_display /tmp/d7-display.json /tmp/d7-browser-{0,2000}
python -Bm unittest discover -s cfsd/geometry/tests -p 'test_*.py'
```

### 未通过项、G 交接与保护核查

- **待 G 的指定 4090。** 两档均 1,500 步，各限时 30 分钟，原版 `--kind rig --rounds 0`。37 张 CAM02 做梯度、4 张做内部监测，内部测试帧参与过种子地图。SegFormer B3 只做遮罩；未调用 Difix 或生成伪视图。训练墙钟、PyTorch 峰值显存、训练后字节／点数、同预算优化收益、前车及细杆的训练后表现和硬件视频均未测。G 按固定相机输出 48k/120k 初始和训练后四组。共同支持 PSNR 与深度用于区分加点与拟合收益；同预算训练会同时改变几何与外观。GPU 不可用时直接读取已发布的纯几何。四组计分器另用解析 CPU 小样核对，单个共同像素的预期 28.1308 dB、2 m 均匹配。[命令、资源、输出与回退](HANDOFF.md)
- **实测拒绝路径。** `python -m cfsd.geometry.round7_rig "$K/evaluation" "$SNAPSHOT" "$NEW"` 返回 `ValueError: expected B round 6 KITTI 0009 observed-only index`。在 CPU 以 `CUDA_VISIBLE_DEVICES= python -m cfsd.geometry.round7_train "$FIXED" "$NEW"` 运行，返回 `RuntimeError: requires G's designated RTX 4090`。云端查询 SegFormer 来源修订 `curl -fsSL --max-time 12 https://huggingface.co/api/models/nvidia/segformer-b3-finetuned-ade-512-512` 返回 `curl: (22) The requested URL returned error: 403`；G 的命令使用本地缓存并记录实际修订与依赖，两个预算应使用相同修订。本轮未下载模型。
- **分支及环境。** R7 首次交接增加适配、命令和两套地图，第二笔增加实测与计分，末笔补报告和清单。相对 R6 基线的完整 diff 全是两个授权目录中的新增文件，无文件删除或合并。第二笔修改了本轮初版文件的格式、训练包校验与交接说明。D 仅推送 `exec/diy-d-geometry`。冻结底座／远端 main 为 `f85a15bfb09632c1699358f60fde584cc8795bbe`；原 trainer、exporter、rig loader 的 Git blob 分别为 `46d735e95bad2949cb0523881f6a7a48750489b4`、`d9149d98eea82f4ed431038cb534d2be1e04eefe`、`5fc6485d8211aeb688693899521433f8b022fe3e`。只读 Challenger_localVLM、localplanner、原 NVS-D 检出 HEAD 分别为 `51e79aa6a22c41a235eb5aaa765491e65f0dc685`、`0e1fd0fff12f9fff7d55b174efd88a19e0cb7487`、`8cdcacfd565d48ca2f9e48249c805174a64095dc`。数据和真值保存在私有临时目录，依赖沿用既有 CPU 环境，16 个既有几何测试通过。清单记录本轮代码及交付物 SHA-256。
