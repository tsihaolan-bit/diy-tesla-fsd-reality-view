# DIY-P0-E-007 · 常驻渲染器与高分辨率交互

Agent E · v7.1 · 追加任务提交 `8584554df7a07f0e37b353190fd7678e2710dad6` · v7.0 任务提交 `e0d973757b0cd1d61ba52f8e2c1a50986186e2ce` · 开发基线 `77ef8577551aafff98ece7505a8d54e1e36a2731` · 成果分支 `exec/diy-e-viewer`。首份 G 交接为 `06f8f31fb73c824fda8b5c2ec05ac6bbbf784895`，完善的渲染和测试代码为 `ca6fdeb7ffe2ec30003b12b07c47306160c28bdf`。[任务单](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/e0d973757b0cd1d61ba52f8e2c1a50986186e2ce/tasks/TASK.md) · [G 的输入、启动及回退命令](HANDOFF.md)

## 侧视车辆重影

KITTI 04 的单份静态地图已经包含历史车尾。D 在 `e42156fbdf9e6289bc2487bb76687cdf4531e3c4` 发布了静态背景和当前车辆的分层地图。E 使用 C `e94f0cc5f4fe2718c94c4ae5f7a692888ca40ee7` 的世界机位、画布与测量区域复验。中帧已穿空位置的残留命中由 207 降到 12，末帧由 244 降到 12；当前车尾的 287、294、326 个测量位置全部保留。E 在同一世界侧视的单载、连续切换、暂停回看、重复选择和恢复实时中，旧图及修正图各 9 张读回，同份地图的 RGB 差异均为零。D 的独立 bundle 测试另记录一次首次切换有 5,903 个像素差异，其可见层和源身份正确。侧视实测及复跑见专题。[侧视归因、保留计数与画面](SIDE_GHOST.md) · [v7.1 任务单](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/8584554df7a07f0e37b353190fd7678e2710dad6/tasks/TASK.md)

本报告封存用户指定的 v7.1。执行期间任务发布分支已推进到 v7.3（`f311a3ea19a7747fc41f1606ef089fe0b694123b`）；作者原版 Way A / Way B 属于该后续任务。

## 实现及绑定

在 `/sync?live=1&renderer=resident` 中，一个 iframe 和一个 Three.js WebGL 上下文常驻。最多两个 Spark 渲染实例分别持有当前地图与备用地图。备用地图独立加载 SPZ、校验时间线、解码并按目标车体位置排序。Spark 显示映射包含正确 mesh 且点数相符，原片也已解码，Viewer 才在一次同步提交中换地图、帧、车体位姿与原片。保留相对于车体的相机位置和观察点。替换备用 mesh 时显式释放，销毁页面时释放两个 Spark 实例。过期请求取消，尚未开始的准备工作只保留最新一项。静态截止以外的对象容量或车体变化触发原 bundle 路径。原片和米制地图独立，模型旁路默认关闭。

道路对照使用第六轮 KITTI Raw 0009 的相同输入与六块 SPZ。B `d0ad529fd6d8197dbc41f46d19a01d067ea2a016`，D `6713726fbb082ab544e92b2d177e1016c53b369d`，E 基线如上。原始输入为 CAM02、Velodyne 和 OXTS，传感器共有窗 5.155388179 秒。建图索引 SHA-256 `d6c0684354e2ee4b7bb3bb1a64e1a870dec5383997e394a2f90d52758d49cfba`，D Web 索引 `49ccc78fc3e6b9ff4b649f0590ef4cb53af67b6d2deb855cfc089c1344cf9fc6`。41 张原片建图，10 张整帧留出。客户端对软件浏览器实际取到的 SPZ 响应再做 SHA-256 核对，并验证曝光 ID、快照、时间线帧号和原始车体矩阵。几何像素数来自有无 Spark 的 framebuffer 差。[R6 来源、许可、位姿及哈希](../round6/ROAD.md)

## 持续移动与截止发布

以下为云端 Chromium、ANGLE SwiftShader、纯 DIY 几何。每个表格单元对应一轮独立浏览器。操纵同一跟随相机持续轻微水平摆动，两个路径都允许最高 60 Hz 调度，固定整数绘制缓冲。回放端按约 1.034 秒间隔依次提供真实归档的六个截止，地图发布频率和绘制提交频率分别统计。提交间隔包含前端调度、切图和软件绘制等待。发布至像素计时包含轮询、加载、排序和实际读回。表中最长卡顿为相邻移动绘制提交之间的最大间隔。

| 实际画布 | 路径 | 移动间隔数 | P50 / P95 / 最大（ms） | 首开（s） | 实际发布 Hz | 画出地图 | 末次发布→像素（s） | 末块像素 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 320x180 | [bundle](evidence/bundle-320x180.json) | 33 | 27.1 / 5144.7 / 6351.1 | 10.069 | 0.958 | 2/6 | 22.211 | 19,761 |
| 320x180 | [resident](evidence/resident-320x180.json) | 31 | 484.7 / 3435.6 / 4059.5 | 9.178 | 0.966 | 2/6 | 14.892 | 18,981 |
| 640x360 | [bundle](evidence/bundle-640x360.json) | 31 | 459.5 / 5507.7 / 6847.5 | 11.262 | 0.965 | 2/6 | 25.700 | 77,629 |
| 640x360 | [resident](evidence/resident-640x360.json) | 32 | 303.5 / 4036.2 / 4675.7 | 11.418 | 0.966 | 2/6 | 13.852 | 76,905 |

地图发布计时从测试发布器开放相应截止算起。真实 D 写完到像素的计时见下节。图层未训练，未知区域保留原始几何空洞。软件光栅化不产生可归属的 RTX 显存数字。G 脚本在个人机验证 WebGL 的 RTX 4090 身份、记录 nvidia-smi 的整卡占用与卡 UUID，实际画布阶梯覆盖 640×360 至 2560×1440。G 的实测显存、硬件帧间隔和视频尚待个人机运行。

## 30 秒真实机器人与失败轮次

AZIMUT-3 室内实录固定为 B `fc6f12640153fb78994b221aff4d00dba42a335d` 和 D `f231fb4182815c5bf82f84d8bf52e11e599b11ab`。29.987 秒的 198 批 RGB-D 建图、49 帧留出，输入索引 `5367977d486ac351f7e0aa64d6baf882482dd498ec98e7114735fb98ba3bee58`。整段按源时间 1× 发送。第 197 批末块对应 `az3-0246`，截止 `1368730093379422240` ns，期望 SPZ `419dbad0ae8877d22699fc308e19a7f74ce96c526d4297c8c53812e11651ff39`。

| 代码与单向延迟 | 首开 s | 导航至末块 s | D 末批排队 s | D 写完至像素 s | 末块变化像素 | 55 s 门槛 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| [首份 0 ms](evidence/robot-0.json) | 10.418 | 60.308 | 15.525 | 12.502 | 19,698 | 超时 |
| [首份 2,000 ms](evidence/robot-2000.json) | 11.918 | 51.052 | 4.488 | 11.971 | 19,698 | 通过 |
| [优化 0 ms](evidence/final-robot-0.json) | 12.738 | 56.825 | 11.467 | 11.129 | 19,698 | 超时 |
| [优化 2,000 ms](evidence/final-robot-2000.json) | 11.178 | 55.344 | 11.934 | 9.152 | 19,698 | 超时 |

首份代码的 0 ms 轮次超过 55 秒导航门槛，D 末批在队列等待 15.525 秒。两档交互轮均完成末帧、历史侧视和恢复实时，历史按键至像素分别 1.390 / 1.782 秒，恢复末帧均为 19,698 个变化像素。2,000 ms 档还在输入继续到达时验证了冻结的历史画面。末轮 0 / 2,000 ms 导航分别为 56.825 / 55.344 秒，两者均超过 55 秒门槛。这两档使用目标帧位姿排序，激活时省去一次重复绘制。各阶段以同机单调时钟关联，数据不足以估计固定的性能增益。[首份 0 ms](evidence/robot-0.json) · [首份 2,000 ms](evidence/robot-2000.json)

## 操作验证与复跑

Raw 0009 常驻路径解码全部 41 个观测帧。让旧 SPZ 响应晚到，期间连发 32 次跳转，只有最后一个请求提交。注入错误 `static.spz: HTTP 503` 后原画面保持，重试成功。旧的发布截止被拒绝，断线时可保持历史画面，重连后恢复实时。缓存实测两份 mesh、一份活动 iframe，两次释放，组内等待队列末值为零。改变目标车体尺寸触发 bundle 回退，记录 3,280 个几何差异像素。合成图层测试在同一侧视切换 StreetNVS / AnyView-DVS 的协议 mock、请求超时与过期请求，纯 DIY 保持有效。实际模型推理及 GPU 画面待测。[压力及回退事件](evidence/stress.json) · [合成图层](evidence/layers.json)

道路和 GPU 的完整环境变量及服务命令见首份交接。在 E 根目录执行下面的 CPU 对照与故障注入。每条测试写入自己的私有产物目录。

```bash
node cfsd/viewer/tests/render_ladder.cjs --sizes 320x180,640x360 --out ../private-r7-cpu
DIY_RENDERER=resident DIY_ROAD_STRESS=1 DIY_ROAD_FAULT=1 DIY_ROAD_URL=http://127.0.0.1:18972 \
  DIY_ROAD_CAPTURE="$K" DIY_ROAD_OUT=../private-r7-cpu/stress.json node cfsd/viewer/tests/road_replay.cjs
node cfsd/viewer/tests/render_ladder.cjs --hardware --out ../private-r7-4090
```

机器人复用第六轮相同包、体素、采样和点数参数。以下命令沿用第六轮 RESULT 的 `DIY_R5_PACKETS`、`DIY_R5_FINAL`、`DIY_R5_A_PACKAGE`、`PYTHONPATH` 和 D 参数。两个输出目录须为新路径。[机器人准备命令](../round6/RESULT.md)

```bash
export DIY_RENDERER=resident DIY_R5_QUIET=1 DIY_R5_FINAL_TIMEOUT_MS=55000 DIY_R5_RESUME=1
DIY_R5_DELAY=0 DIY_R5_OUT="$V/r7-robot-0" node cfsd/viewer/tests/round5.cjs
DIY_R5_HOLD_DURING_FEED=1 DIY_R5_DELAY=2000 DIY_R5_OUT="$V/r7-robot-2000" node cfsd/viewer/tests/round5.cjs
```

单测通过 Python 18 项和 Node 9 项。冻结底座清单 251 文件校验无异常，`Challenger_localVLM/PROVENANCE.json` SHA-256 为 `e254df3c523e00764a3e6b5a5dc17a46655b35cb8d82695fb526e18a2604c1ea`。自任务基线只追加到本成果分支的授权目录，逐提交无越权路径、文件删除和合并。原始媒体、SPZ、私有采集包及浏览器缓存保存在 Git 外，专题内的缩略对照图随 KITTI 许可发布。个人机硬件渲染、板卡显存和显示器实际呈现延迟待测。授权范围及逐文件变化见[交付清单](FILES.txt)。[Python](evidence/python-tests.txt) · [Node](evidence/node-tests.txt) · [证据校验](evidence/SHA256SUMS)
