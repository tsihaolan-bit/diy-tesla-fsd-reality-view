# E · 真实车辆轨迹与主 F 时序捕获

[下载 Windows 捕获包](trained-capture/CFSD-Trained-Capture.zip)。本轮任务 taskE@acedc5d，匹配 [D 的保覆盖导出](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/2052cb4/reports/DIY-D/round7/RESULT.md)。在解压目录执行以下命令，令 `$Coverage` 指向 D 的新输出目录。

```powershell
.\Capture-Trained-KITTI.cmd --follow --coverage $Coverage --no-diagnostics
```

场景绑定按曝光时戳读取 world_FLU 车辆轨迹，保留缺失关联。显露区域的当前帧偏置同时考虑亚像素重投影邻域中的旧车辆身份。跟车片沿用 F 的 151 个机位。曝光绑定、空帧回退与 31 个 Slang 像素用例在云端 CPU 通过；本版拖尾变化需以 F 的实机成片为准。

# DIY-P0-E-007 · 训练后画面缺失与严重拖影

E 已将时序修复接入 F 的侧视全光追与跟车捕获，入口复用原地图、checkpoint 和机位。F 原片 2.500 s 对应第 24 号曝光，原生视图已出现上下两段红色轮廓。新版实机录像、路面可见率与拖尾改善量待 F 的 5070 Ti 实测。[下载可运行包](https://raw.githubusercontent.com/tsihaolan-bit/diy-tesla-fsd-reality-view/1c59c12abb9a3b3a89f2a5568549f4ceba93f342/reports/DIY-E/round7/trained-capture/CFSD-Trained-Capture.zip) · [本次结果、同机位截图和复跑命令](trained-capture/RESULT.md)

# DIY-P0-E-007 · v7.9 连续跟车回放

[下载当前 KITTI 时序修复启动包](https://raw.githubusercontent.com/tsihaolan-bit/diy-tesla-fsd-reality-view/35ee3f3fcda7cd552afad8f63aeaaebaa53a9fb8/reports/DIY-E/round7/replay/CFSD-KITTI-Replay.zip) · [实测、哈希与复跑命令](replay/README.md) · [播放 F 的同机位天空修复对照](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@9769dc1ae1ffabd5c80075d0e68ffc107c5e0777/reports/DIY-F/round7/media/KITTI-0009-sky-repair-1x.mp4)

本轮 E 实现 `35ee3f3` 在同一原生入口将每像素运动、深度与显露区域接入 DLSS SR。云端验证了 41 曝光实录地图、16 个受控像素用例、单曝光当前车辆和全量原生编译。F 的视频记录了天空过滤地图；E 新时序路径的 5070 Ti 对照仍待实机。

## v7.6 KITTI 0009 原生显示

Agent E · [任务提交 8006971](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/8006971d86ab6d7fe115d6d1d67e0d3fc352743a/tasks/TASK.md) · 审核基线 `77ef8577551aafff98ece7505a8d54e1e36a2731` · 成果分支 `exec/diy-e-viewer`。首个可运行绑定 `1ef782815d20add5dc91e8b1990b1c9ffef18c7c`，同机位校验 `a65f32eced306e61dcff30820d2a21ce9776e7b8`，D 同图原生工程包 `c2d4b4f612e867547b2e646bdb50e8d1eea514e9`。

**先看图。** 两张都是干净的作者 Viewer 在 2.000 s、1280×720、DPR 1 的实际云端截图。输入为 41 帧 CAM02、Velodyne 实测深度和 OXTS 位姿生成的 48,000 点静态地图，训练 0 步，动态层为空。画面所见白色自车为作者车模。内外参、原始观测与输出按 KITTI CC BY-NC-SA 3.0 用于非商业研究。[跟车图](native/measured/tesla.png) · [侧视图](native/measured/side.png) · [逐图 SHA-256、实绘相机与已载点数](native/measured/capture.json) · [来源和许可](native/measured/NOTICE.txt)

**F 可直接打开的原生对照包**为 456,671 B，SHA-256 `91a448a60445c335d1a42119bce7dcb83ef3457b06f6de71bd507f47d3b566f0`。解压即有静态 SPZ、地图绑定、跟车/侧视工程和连续轨迹。以下命令从 E 检出根目录运行，`$Viewer` 指向 F 本机 NVIDIA vk_gaussian_splatting 2026.2.12 可执行文件，解压目录选新路径。云端验证到原生 C++ SPZ 解码与工程文件读回，Windows 画面稍后由 F 回传。[下载原生工程 ZIP](native/measured/kitti0009-velodyne-native.zip)

```powershell
$Zip = "reports/DIY-E/round7/native/measured/kitti0009-velodyne-native.zip"
Get-FileHash $Zip -Algorithm SHA256
Expand-Archive $Zip kitti0009-control
& $Viewer --size 1280 720 --inputProject "$PWD/kitti0009-control/handoff-tesla.vkgs"
& $Viewer --size 1280 720 --inputProject "$PWD/kitti0009-control/handoff-side.vkgs"
```

**F 自建图入口。** D 的 `map.sh prepare / fuse / serve` 在 F 主机独立 WSL2 环境运行。首份预期位置为 `$WORK/site/scenes/fused/static.spz`，融合完成时为 0 步。训练和 finish 完成后分别从训练日志、train_gs.json、trained-scene.sha256 取得实测步数、场景哈希以及完整动态层。两阶段分目录，向 E 工具传入整个场景。F 公布的最近成果 SHA 为 `06aef9770cc106b33885f17afbbfb66363abfe7d`，截至本次核查尚无本轮实机首图、真实路径或 SR 帧时间。[D 的原版建图命令](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/6865c3de31995aa09d79a83853e1160f86147681/reports/DIY-D/round7/kitti0009/HANDOFF.md) · [E 的重绑与截图命令](native/HANDOFF.md)

```powershell
python -B cfsd/viewer/native/bind.py "$Scene" "$NewOut" --stage untrained
& $Viewer --size 1280 720 --inputProject "$NewOut/handoff-tesla.vkgs"
```

## 实际联调

| 输入或验收项 | 实测 |
|---|---|
| B 与 D 固定输入 | B 交接 `51d306c9edbbcd811ca4d123d21ba2d20f81d299`，整数像素中心实现 `68b23f033cb7a7f611b20634dc1c7fb1477e5c50`。E 用原 41 张 1242×375 CAM02 建图曝光，观测索引 `d6c0684354e2ee4b7bb3bb1a64e1a870dec5383997e394a2f90d52758d49cfba`，整数 Rig 索引 `898c36484cf1f0b00500bd02d9fcb919619849a729afe97a86babdffed9eeb68`，测量深度缓存索引 `b225d20fbce5b8accf2b91cb0e46a9b78a650f9605078cb90c716f0bab76e049`。 |
| 原版 CPU 链路 | 独立复跑 D `6865c3de31995aa09d79a83853e1160f86147681` 的 measured-cache、作者 `f85a15bfb09632c1699358f60fde584cc8795bbe` 的 run.py 和 export_web3d.py。融合 262,866 点，导出 48,000 点、41 张前视图，0 个对象文件。SPZ `602edbab4749bfe0bd488394bf2aa2fc80fe655663be46a7e79f81e26176f5af`、时间线 `9f9d185b159f1fe34d62374eac38a4077e99a9d2e0193387f33fcabd8e870d7f` 均与 D 发布值一致。[D 的原始实测](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/6865c3de31995aa09d79a83853e1160f86147681/reports/DIY-D/round7/kitti0009/cpu-evidence.json) |
| 图、机位与轨迹 | 解包复核全部 84 个工程和逐工程资产哈希。两段 30 Hz 路径共 314 个采样（含末时刻），轨迹 SHA-256 `f00a994443778fe72626392f1bfab4fb9a400d6376bd37780de1be9799c92cc4`，回放清单 `6568d0f5e167defcdf9ae166f6c6771d5414498a75fbdcb56aa8d886f8a059b4`。两个截图对应最近曝光索引 16。相对实际 draw call 的最大眼点分量差 7.11×10⁻¹⁵ m、朝向差 4.72×10⁻¹⁶。 |
| 车辆层 | 另外用 D 的 Raw 0009 分层回归末帧。NVIDIA 样例随附 C++ 解码器读到静态 48,000 点及当前车辆 62 点，车辆 SPZ `f16d6be47bf1b85fbbd8f2c98932caedaaa5c58edb10da0096c7f9847be3461a`。作者 Viewer 两机位各完成一次对象换入。Spark 的动态槽分配 2,048 个位置，文件内实际 62 点。无前帧车辆对应关系。层移除另用空与零点对象通过回归。[末帧侧视](native/foreground/side.png) · [逐次读回](native/foreground/capture.json) · [该层来源和生成命令](SIDE_GHOST.md) |
| SR 输入和运行状态 | 写好基于官方 NGX 的 SuperSampling Quality 尺寸查询、创建、求值接口。按 NVIDIA 样例对应的 SDK 310.5.0 编译成目标文件，并核对 CreateFeature1 和 EvaluateFeature_C 外部符号。真实静态点的 CPU 反投影残差 <10⁻¹² 像素。GPU 的逐像素深度、动态前景向量、NGX 求值、SR 开关画面、VRAM 和 p50/p95 尚待 F 实机。样例默认开关触发 Ray Reconstruction，独立 SR 仍需接入常驻主循环。[接口、证据、剩余接线和三臂实测顺序](native/SR.md) |
| 环境与体积 | Linux x86-64、私有 Python 3.12.14、Torch 2.8.0+cpu、OpenCV headless、系统 Chromium SwiftShader。无模型权重下载。整数 Rig 34,622,257 B，缓存 133,671,710 B，融合包 6,766,774 B，完整 Web 导出 2,143,384 B，原生工程各文件合计 596,307 B。 |
| 阻塞原文 | 目标机独立 SR 尚无执行记录。云端运行 `nvidia-smi -L` 返回 `nvidia-smi: command not found`（127）。私有环境运行 `python -B -c 'import depth_pro_2'` 返回 `ModuleNotFoundError: No module named 'depth_pro_2'`（1）。云端实测深度和 Windows Depth Pro 质量路径分别登记。 |

现有 Viewer Python 18 项、Node 9 项，以及新绑定回归 2 项均通过。审核基线以来逐提交检查授权目录、删除和合并。冻结底座清单 251 文件一致，PROVENANCE.json SHA-256 `e254df3c523e00764a3e6b5a5dc17a46655b35cb8d82695fb526e18a2604c1ea`。Challenger_localVLM、localplanner、StreetNVS 工作树干净，HEAD 分别为 `51e79aa6a22c41a235eb5aaa765491e65f0dc685`、`0e1fd0fff12f9fff7d55b174efd88a19e0cb7487`、`fd002eafa62589bd84d44f87e4fc8461fcec3354`。复核期间任务发布分支已推进到 v7.7 的 51 组多传感器任务 `6e71402afc9af022d03cb61375dec23f6e1b7098`。上述结果对应用户指定的 v7.6，以下保留前轮报告。

---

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
