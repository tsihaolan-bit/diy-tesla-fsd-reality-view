# DIY-P0-C-006 · 留出评测

**第六轮结论**　C 复现了 D 发布的三个 KITTI 检查点，三个 SPZ 均逐字节一致。以相同曝光截止比较，D 第六轮的历史地图在 KITTI、outdoorA 和 AZIMUT-3 均损失有效深度覆盖。真实机器人 198 批数据用 1× 回放时，0 / 2,000 ms 两档均自动画出末帧。

|工位|实际读取的固定提交|
|---|---|
|C 任务 v6.2 / 开发基线 / 首份交接|60c7f2dcb16e75f31322649d4b6d62b406bca27e / 014d9a9b063cb2a74510349d4e2675f5ac27368c / 614d709d587b3c4b0e589e8e94dce9ebe4ac0c9f|
|B 观测、回放和快档|38f209164a8915bd48eae9975c00770b5e985218|
|D 第六轮候选|7abf75d98710c085b34a1119963e2e4cfc193e5f|
|D 第五轮基线|6713726fbb082ab544e92b2d177e1016c53b369d|
|E 正式场景|77ef8577551aafff98ece7505a8d54e1e36a2731|
|B 端到端日志所用 A / E 默认 / E quiet|7a0fb763211df4ecdb57269798989a75377a6771 / 5a56f957273922d3e5ea8e4bce3e8a9b521df60e / bcb89c596ef1cf9fbdae0219d796af94db71f8e4|

## D 正式候选与第五轮同截止对比

实际运行 D 发布的 `round6_replay.sh ... 0 warm 20`。KITTI 的 0 / 20 / 40 号快照逐一匹配发布者的源图哈希、源曝光、几何点数、完整时钟截止和 SPZ 字节。末块为 48,000 点，SHA-256 为 2360010c5c82a209eb8491a51c1ef109c6930ea07378515ceacf4f23a3b4a3b6。C 用同一 D 提交独立生成 outdoorA 的七个快照和 AZIMUT-3 的七个快照。三段均只在截止前已可用的快照上评分。两段约 5 / 15 秒的 1× 输入到末图生成墙钟为 5.545 / 15.439 秒。[D 正式清单](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/7abf75d98710c085b34a1119963e2e4cfc193e5f/reports/DIY-D/round6/kitti-frames.json) · [KITTI 指纹](evidence/kitti-d-bindings.json) · [outdoorA 指纹](evidence/outdoor-d-bindings.json) · [AZIMUT-3 指纹](evidence/az3-d-bindings.json)

|实际 D 发布节奏，覆盖 / MAE|同截止最近单帧|R5 历史|D6 历史|逐包处理和导出累计 R5 / D6|
|---|---:|---:|---:|---:|
|KITTI CAM02，10 个目标|1.65% / 2.610 m|0.70% / 1.725 m|0.33% / 1.804 m|3.82 / 4.01 s|
|outdoorA 左相机，24 个目标|55.00% / 0.276 m|10.35% / 0.565 m|8.02% / 0.837 m|8.93 / 9.41 s|
|AZIMUT-3 RGB-D，49 个目标|37.78% / 0.073 m|3.20% / 0.146 m|3.03% / 0.193 m|18.73 / 15.25 s|

R5 逐个读取同一份 D6 入站包，在 D6 的实际发布序号强制生成快照。审计每张图中所有源曝光的 RGB 和深度哈希，并将两张图的可用时刻共同锁在这些源测量全部就绪之后。R5 的原生截止、D6 的包含位姿截止均保留。R5 的累计时间来自已到齐的包，D6 来自流式接收；两者的差值也包含同机调度影响。KITTI 三张图中最后一张晚于全部留出，不能拿来补早期画面。新显露区域覆盖 R5 → D6 为 KITTI 3.61% → 1.57%、outdoorA 20.63% → 17.74%。outdoorA 近景覆盖从 9.92% 降至 6.98%，远景从 15.02% 升至 19.29%，相同有效像素上的 MAE 从 0.787 升至 0.872 m。KITTI 0004 的有效交叠由 571 降至 266 像素。三个逐帧清单均含近远景、遮挡、共同支持像素和截止。[KITTI](evidence/kitti-d-scores.json) · [outdoorA](evidence/outdoor-d-scores.json) · [AZIMUT-3](evidence/az3-d-scores.json)

真实 CAM03 上，单帧 / R5 / D6 覆盖为 1.63% / 0.73% / 0.33%，MAE 为 2.648 / 2.041 / 2.025 m。D6 重新显露区域覆盖仅 1.69%。这一排数值采用 D 的真实稀疏发布节奏，下面的高频试验另表给出。[D6 右相机评测](evidence/d-cam03.json)

两段新片的最终 D6 快照均通过 StreetNVS 的 49 位姿 CPU 读取，未知区域掩码错配均为 0。AnyView 实际重读两条源相机窗口，每个源 RGB 哈希和时间都与 D6 累积历史对应。选择的 DIY 输出与模型检查前逐字节相同，未执行权重推理。[KITTI Street](evidence/kitti-d-street.json) · [KITTI AnyView](evidence/kitti-d-anyview.json) · [outdoorA Street](evidence/outdoor-d-street.json) · [outdoorA AnyView](evidence/outdoor-d-anyview.json)

## 跨组实跑

独立重建 41/10 个 KITTI 建图/隔离曝光、96/24 个 outdoorA 曝光，接续机器人 AZIMUT-3 的 198/49。单帧与两张历史地图始终取相同可用截止、相同目标相机及曝光。比较前验证原始包和试验包 SHA、截止、顺序及快照身份相等，并要求迄今全部源测量的最大时刻早于或等于目标 RGB 与深度的最早时刻。[来源、许可、位姿与逐对时间](HANDOFF.md)

下表数值为 **有效覆盖率 / 深度 MAE（米）**。覆盖分母为留出帧中原本有测距的像素，MAE 在双方都有深度的像素上计算，各帧按像素数汇总。历史地图使用 D 输出的静态点中心投影，单帧使用同一截止最近的原始 RGB-D。双目深度误差表示与左、右一致性过滤后的估深的一致程度。不同场景不合并计算。

|片段与留出数|最近单帧|R5 历史地图|B 快档历史地图|建图墙钟 R5 → B|
|---|---:|---:|---:|---:|
|KITTI 0009 前相机，10|6.69% / 1.115|3.50% / 0.771|3.15% / 1.014|8.45 → 6.54 s|
|outdoorA 室外机器人，24|91.84% / 0.178|12.68% / 0.519|9.90% / 0.800|16.55 → 14.47 s|
|AZIMUT-3 机器人，49|93.61% / 0.032|6.79% / 0.146|5.48% / 0.185|32.43 → 26.69 s|

此档 R5 使用 0.055 m 体素、每包 16,000 采样、65,000 点上限；B 快档使用 0.075 m、7,000、48,000，均开启 packed。为每个留出曝光在最近可用包增设共同发布点，保留原发布点。墙钟为单次逐包 apply 累加，包含解码、融合、导出和持久化；输入预先释放，私有 CPU 上有并行工作，不能据此推断实时播放延迟。R5 和 B 在两张历史地图共同覆盖处的 MAE 分别为 KITTI 1.016 / 1.099 m、outdoorA 0.702 / 0.753 m、AZIMUT-3 0.215 / 0.220 m。[KITTI](evidence/kitti-maps.json) · [outdoorA](evidence/outdoor-maps.json) · [AZIMUT-3](evidence/az3-maps.json)

|B 快档相对 R5|近景覆盖 <10 m|远景覆盖 ≥10 m|重新显露区域的覆盖|
|---|---:|---:|---:|
|KITTI|4.96 → 3.64%|2.66 → 2.88%|9.57 → 11.59%|
|outdoorA|11.89 → 8.34%|21.26 → 26.90%|32.46 → 27.90%|
|AZIMUT-3|6.79 → 5.48%|无有效远景测量|11.37 → 12.16%|

重新显露按目标测点回投至源相机、被至少近 5 cm 的已观测表面遮挡来识别。前后冲突分开计数，动体分割与逐点去畸变未测。覆盖下降最大的单帧例子为 KITTI 0004（2,499 → 1,229 个交叠像素）、outdoorA 0024（36,182 → 19,641）和 AZIMUT-3 0084（26,257 → 12,366）。逐曝光误差和近远景分母见上述 JSON。

**右侧相机。** 从相同固定 KITTI 镜像只补读 CAM03 的十张留出原片及其时钟。用标定平移换算真实右相机位姿，原留出 Velodyne 测点在右相机重新 z-buffer。最近 CAM02 单帧、R5 历史和 B 快档在 CAM03 上的覆盖依次为 6.79%、3.69%、3.16%，MAE 为 1.323、1.156、1.301 m。重新显露区域覆盖分别为 57.80%、9.53%、11.14%。CAM03 为右侧前向双目相机；90° 侧视的真实独立测距仍缺。[CAM03 每帧、标定与哈希](evidence/cam03.json)

**E 正式发布节奏。** C 实际调用 E 的 road_session，两段末块 static.spz 哈希分别与 E 发布的 5dfd9fa29fa37d06864e92931e39e4c1882bcf1d376bae9b063bad237b7c2f1c、153cb3f2366252324a4e0b8fcf7485cc4e8607942c0c6a54172aaf5f9026ec0d 一致。再以同一 E 入口、相同包和发布点运行 R5 参数。E 为 0.12 m、20,000 采样、35,000 点、未开启 packed。E 与 B 的快照节奏不同，应在各自配对内比较。

|E 发布节奏|最近单帧|R5 历史地图|E 历史地图|建图墙钟 R5 → E|
|---|---:|---:|---:|---:|
|KITTI 0009|2.94% / 2.146|0.62% / 1.228|1.19% / 0.944|6.27 → 6.81 s|
|outdoorA|67.67% / 0.239|11.68% / 0.535|7.20% / 1.199|11.08 → 15.73 s|

outdoorA 的近景覆盖从 11.09% 降到 5.39%，远景从 18.10% 升到 26.98%。两张地图共同支持的像素上，误差仍从 0.995 m 升到 1.171 m。[KITTI](evidence/kitti-e-maps.json) · [outdoorA](evidence/outdoor-e-maps.json)

**C 实际打开 E 软件浏览器。** KITTI 的 6 个块、41 张建图原片及 outdoorA 的 13 个块、96 张原片均通过解码，留出进入目录 0 张。选择历史中块、切侧视、断线保持、恢复到末块均完成。中块侧视得到 5,182 / 8,636 个差异像素，切换耗时 4.482 / 2.391 s，末块为 3,780 / 9,314 个差异像素。此处为归档回放的像素证明，质量误差由上表独立测量。[KITTI](evidence/kitti-viewer.json) · [outdoorA](evidence/outdoor-viewer.json)

KITTI 首次将 B 全传感器截止 1317042510149705771 传给 E 的 `--final-cutoff-ns`，原命令 `node "$w/E/cfsd/viewer/tests/road_replay.cjs"` 报 `page.waitForFunction: Timeout 120000ms exceeded.`。已画出末片但末几何身份未命中。复跑脚本改为读取已发布地图截止 1317042510139874304，重新通过整个回放。源的完整测量就绪时刻仍用于防前视。[失败事件](evidence/kitti-cutoff-timeout.json)

## 双模型 CPU 入口

AnyView-DVS 固定 11b7189e81087017265a72777a409896ea9f4098，从只有目标相机清单的目录生成输入。官方 load_episode 读取 KITTI 的 9 帧与 outdoorA 的 21 帧，CPU 验证 54 / 126 条射线见证，最大误差 0.001919 / 0.001934。每个目标有单独的源截止。窗口内后段源晚于前段目标，离线窗口读取不能证明神经模型逐帧在线时序。两次均选中纯 DIY 输出，GIF 与 B 在相同目标上的回退哈希一致。[KITTI](evidence/kitti-anyview.json) · [outdoorA](evidence/outdoor-anyview.json)

StreetNVS 固定 fd002eafa62589bd84d44f87e4fc8461fcec3354。短窗真实留出命令 `python -m cfsd.enhance.model_windows street CAPTURE REFERENCE OUT` 分别返回 `ValueError: only 10 source/target pairs, need 49` 和 `ValueError: only 24 source/target pairs, need 49`。改用各自冻结的真实末图和规划横移的 49 个相机位姿，两次均经过官方 load_sample、内参、位姿、可见测点及米制深度验证。黑色表示已投影支持，白色表示未知，1,520,960 / 3,763,200 个掩码像素均零错配。规划视角缺对应的实拍目标，这两条曲线不能用于评定模型生成画质。[KITTI 条件](evidence/kitti-street.json) · [KITTI 掩码](evidence/kitti-mask.json) · [outdoorA 条件](evidence/outdoor-street.json) · [outdoorA 掩码](evidence/outdoor-mask.json)

## 30 秒实时回归与失败

C 在本机从空输出目录独立运行 B 真机回放、D 融合与导出、E 最新 Viewer 和 A 的浏览器检查，未输入交互。D6 的 0 / 2,000 ms 两档各跑三次，均为 3/3。下表从复播起点计时。两档均显示 az3-0246、同一几何截止 1368730093379422240、相同的 8,979 个变化像素及相同的 SPZ 和原片指纹。第五轮 D 在同一 E 上另测两档，环境生成 30.587 / 32.607 s，自动末绘 40.021 / 40.546 s。单次试验中的延迟差包含浏览器排队与软件绘制波动。运行的旧 D 2,000 ms 包装脚本曾被同时写入，shell 报 `delay-ms: command not found`，该次作废；重新使用固定脚本完整跑通。[D6 0 ms](evidence/live-d6-0.json) · [D6 2,000 ms](evidence/live-d6-2000.json) · [R5 0 ms](evidence/live-0.json) · [R5 2,000 ms](evidence/live-2000.json)

|D6 延迟与次数|三次末图生成（秒）|三次自动末绘（秒）|
|---|---|---|
|0 ms，3/3|30.335、30.490、30.746|41.155、37.374、37.975|
|2,000 ms，3/3|32.361、32.345、32.550|40.868、38.632、38.841|

六次的源索引、198 批顺序和字节哈希、末几何 SPZ、末张原片及像素变化数均一致。复跑另外两次使用全新的试验目录，复用相同输入。[0 ms 第二次](evidence/live-d6-0-t2.json) · [第三次](evidence/live-d6-0-t3.json) · [2,000 ms 第二次](evidence/live-d6-2000-t2.json) · [第三次](evidence/live-d6-2000-t3.json)

C 另外重建合成 64×40 双相机整段，600 个建图曝光、300 个隔离目标。在 D6 上以 1× 时钟实际发送 300 批，两档均完整确认；末图生成 30.164 / 32.138 s。已逐批核对数据哈希、曝光和截止，最终 SPZ 两档同为 4c8d2ba9feb68223c56fdc710bb3de36f395b9104a56b9cc3ebdde82d061406a。[D6 合成回归](evidence/synthetic-d6.json)

C 对 B 已发布的逐批发送/接收日志重新关联并计算。0 / 2,000 ms 两档的测量字节哈希、曝光、截止与顺序一致。真实 AZIMUT-3 共 198 批，发送至可读中位数为 0.224 / 2,000.469 ms，末批 az3-0246。30 秒合成回归共 300 批，中位数为 0.254 / 2,000.543 ms，末批 front-0299、left-0299。

B 使用 A/D/E 固定代码执行的真实机器人浏览器默认 0 ms 末帧自动追平 3/3，起播至末绘 56.810、57.101、54.936 s；2,000 ms 档 1/1，76.800 s。较早 E quiet 候选在 0 ms 档 2/3，46.803、超时、42.84 s；2,000 ms 档 1/1，48.24 s。失败命令为 B 的 `B006_QUIET=1 bash reports/DIY-B/round6/repro_latest.sh ROBOT NEW_DIR NODE_MODULES`，浏览器报 `Browser condition exceeded 95s`，未证明最后几何像素。成功试验均绑定同一末块、原片和 8,979 个变化像素。A 主持的新候选正式同机汇总仍待交付。[C 逐行复核及完整超时](evidence/transport.json) · [B 原始计时与失败记录](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/tree/38f209164a8915bd48eae9975c00770b5e985218/reports/DIY-B/round6/logs)

## 从 C 成果分支根目录复跑

先创建新的私有工作目录。已有上轮 AZIMUT-3 包时，把第二行的最后一个参数换为该包根目录；仅跑两个新增片段时可省略此参数。AZIMUT-3 获取命令为 `bash cfsd/enhance/round5_robot.sh /tmp/c5-robot`。运行环境使用 Python 3.12、NumPy 2.3.5、Pillow 13、FFmpeg。B 双目解算另在固定 OpenCV 5.1.0 环境内运行。模型脚本支持复用固定提交的源码和已有私有 CPU 依赖，见脚本环境变量。

```bash
bash cfsd/enhance/round6_inputs.sh /tmp/c6-inputs
bash cfsd/enhance/round6_replay.sh /tmp/c6-inputs /tmp/c5-robot/robot
bash cfsd/enhance/round6_models.sh /tmp/c6-inputs
bash cfsd/enhance/round6_d_replay.sh /tmp/c6-inputs
bash cfsd/enhance/round6_d_models.sh /tmp/c6-inputs
bash cfsd/enhance/round6_synthetic.sh /tmp/c6-inputs /tmp/c6-synthetic
# 使用 E 固定的本地 Three、Spark 和 Playwright
for s in kitti outdoor; do bash cfsd/enhance/round6_browser.sh /tmp/c6-inputs "$NODE_MODULES" "$s"; done
for delay in 0 2000; do
  bash cfsd/enhance/round6_live.sh /tmp/c6-inputs /tmp/c5-robot/robot "$NODE_MODULES" "/tmp/c6-live-$delay" "$delay"
  C6_D6=1 bash cfsd/enhance/round6_live.sh /tmp/c6-inputs /tmp/c5-robot/robot "$NODE_MODULES" "/tmp/c6-d6-$delay" "$delay"
done
PYTHONPATH=/tmp/c6-inputs/D5:/tmp/c6-inputs/B OPENBLAS_NUM_THREADS=1 python -B -m cfsd.enhance.round6_d /tmp/c5-robot/robot /tmp/c6-d6-0 /tmp/c6-inputs/az3-d-pair
(cd reports/DIY-C/round6 && sha256sum -c SHA256SUMS)
```

个人电脑待测项目为 Isaac 实采包的相机、里程计和深度时钟，真侧视遮挡、动态分离，以及相同相机和条件哈希下两种模型的 GPU 输出、显存和时延。从新的私有目录重新生成了两份 B 数据、两组 D/E 地图、CAM03 评测及两种模型的 CPU 条件；两次的逐帧指标、D 快照指纹与模型读取结果一致。负例另验证了曝光重用、时钟错配和索引篡改均会被拒绝。C 组原有 24 项单测均通过，冻结底座 251 个文件核验通过。当前两个独立采集中仅 KITTI 为真实道路且共有 5.155 秒，outdoorA 为 14.873 秒室外机器人。nuScenes 未取得数据，第二条道路及 10–30 秒道路目标未通过。
