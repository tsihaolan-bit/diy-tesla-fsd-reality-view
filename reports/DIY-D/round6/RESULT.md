# DIY-P0-D-006 · 连续真实流的末图发布

Agent D，任务 v6.2，任务提交 `8626b6a490a27b8b32f837a3abf9ff3d3ca4e334`，开发基线 `6713726fbb082ab544e92b2d177e1016c53b369d`，成果分支 `exec/diy-d-geometry`。首份可运行 KITTI 地图于 `7abf75d98710c085b34a1119963e2e4cfc193e5f` 交付。最终验收实现 `e6985e523968787951acb0b73dce6bbcde8be833`。

[看 KITTI 同机位实录与几何](kitti.gif) · [下载首中末米制地图](kitti-geometry.zip) · [复跑两段真实数据](HANDOFF.md) · [发布文件 SHA-256](SHA256SUMS)

### 30 秒机器人主线

在 AZIMUT-3 的 198 个实时 RGB-D 批次上，启用常驻导出进程后，正常传输档最后一批可读至最终地图发布由 380 ms 降到 175 ms；固定 2,000 ms 单向传输档由 383 ms 降到 181 ms。B、D、E 的完整通路在软件 Chromium 自动追到 az3-0246，并通过了末图可见像素及原片解码哈希验证。浏览器显示仍有数秒延迟。

原实录源索引 `5367977d486ac351f7e0aa64d6baf882482dd498ec98e7114735fb98ba3bee58`，时间留出索引 `9286a5952c0567ac386935cb24ef2af4909ea97d6b0c1501361230624f0c11b0`。ROS 原始曝光覆盖 29.986567 秒，198 个批次用于建图，49 帧独立评测。每个批次读取 B 已发送的自足包。以同一台机器单调时钟关联发送、到齐、D 开始、D 原子发布后的 ACK 和 E 的画面事件。相机时钟单独使用原始纳秒值。

| 配置 | 解码及反投影 s | 融合 s | 快照 s | SPZ/网页资产 s | 公共索引写入 s | P95 排队 ms | 最大未确认批数 | 发布总时长 s | 末批清空 ms | D 父进程峰值 MiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 ms / cold | 5.78 | 2.61 | 0.46 | 1.64 | 0.11 | 167 | 4 | 30.369 | 380 | 44.8 |
| 0 ms / warm | 5.64 | 2.81 | 0.17 | 0.44 | 0.11 | 10 | 2 | 30.165 | 175 | 43.8 |
| 2000 ms / cold | 5.49 | 2.56 | 0.50 | 1.90 | 0.12 | 172 | 4 | 32.375 | 383 | 44.5 |
| 2000 ms / warm | 7.56 | 3.89 | 0.19 | 0.63 | 0.13 | 922 | 11 | 32.173 | 181 | 44.4 |

每组均使用同一 640×480 输入、每帧 7,000 样本、48,000 体素上限、7.5 cm 边长和相同快照时刻。cold 与 warm 均使用原有单整数体素键。cold 每个快照启动一次原导出器并压缩中间 NPZ。warm 在隔离子进程中保留同一个上游导出器，每个快照写未压缩的中间静态 NPZ，再写标准 SPZ 与索引。所有快照发布后继续可查。去掉 `--warm-export` 即恢复原导出路径。阶段表按批累加；地图状态、原片落盘、排队和进程启动属于其他开销。单次冷暖对照受共用云 CPU 负载影响。2,000 ms 的 warm 试验中排队 P95 反而增至 922 ms，峰值 11 批，末批仍已追平；整个回放不保证每一批实时。另用未改动的开发基线 D 与 B 官方消费者复测，0/2,000 ms 档清空时间分别为 423/340 ms。[0 ms 默认](az-0-cold.json) · [0 ms 优化](az-0-warm.json) · [2,000 ms 默认](az-2000-cold.json) · [2,000 ms 优化](az-2000-warm.json)

**回放上轮曾出现积压的参数。** A 上轮记录过末批等 37.505 秒、峰值积压 86 批。这里用当时 D 的 `2ad89090f37d74dcb78c8d156aba5e3011bd09dd`、12,000 样本、40,000 体素、8 cm 边长和相同实录，用 B 实测的同一组到达间隔驱动单工作进程。三个试验均消费 198 批，第一批名义到达时启动计时；此项仅测消费端。默认三列体素键的融合累计 11.776 秒，最后等待 2.071 秒，积压峰值 14 批。仅切换已有单整数键后，融合降到 3.434 秒，末批等 373 ms，峰值 8 批。再启用本轮常驻导出及快速 NPZ 后，最后等 184 ms，峰值 4 批。默认、单整数键、常驻导出三档的父/子独立 RSS 峰值分别约 42.3/42.2、43.6/42.4、42.9/32.2 MiB。末批数据支持“融合和快照序列化积压”这个解释；本机这次未复现上轮 37.505 秒的幅度。两端的输入预算相同，工作负载和浏览器争用与原试验有差异。[A 的历史证据](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/7a0fb763211df4ecdb57269798989a75377a6771/reports/DIY-A/round5/RESULT.md) · [旧参数默认路径](former-legacy.json) · [仅换分组键](former-packed.json) · [再优化导出](former-warm.json) · [发布文件一致性](former-parity.json)

**历史与恢复。** 上述 48,000 点预算的 0／2,000 ms 新旧路径逐个检查 491 个发布文件，PLY、SPZ、原片、轨迹索引和支持输出均相同。对 NPZ 解包后比较每个 NPY 成员。KITTI 输入发生乱序并重复一批时，42 次投递只应用 41 批；短暂停顿后也正常追平。另在第 17 批确认后终止 D，重新从完整日志启动，识别 18 个已提交批次，最终 41 批全部恢复。两次扰动的 149 个发布文件、重启的首中末 SPZ/PLY 和最终目录索引与干净运行一致。合成 320×240 双相机的 30 秒回归在 0/2,000 ms 均跑完 300 批，末批清空 278/369 ms，1,365 个发布文件内容一致。[跨版本与扰动对照](parity.json) · [重启证据](recovery.json) · [合成 0 ms](sim-0.json) · [合成 2,000 ms](sim-2000.json)

### 两个新采集片段

| 数据 | 建图 / 留出 | 首、中、末静态点数 | B 播放起至最后地图 | 末批清空 | C 留出轴向深度误差 |
|---|---:|---:|---:|---:|---|
| KITTI Raw 0009，德国 Karlsruhe 周边道路，CAM02 + Velodyne HDL-64E + OXTS | 41 / 10 | 6,590 / 48,000 / 48,000 | 5.704 s | 490 ms | 605 个共同支持像素，MAE 1.804 m |
| IntRoLab stereo_outdoorA，室外移动机器人，标定双目 | 96 / 24 | 3,335 / 48,000 / 48,000 | 15.055 s | 301 ms | 255,545 个共同支持像素，MAE 0.792 m |

B 实际交付提交为 `38f209164a8915bd48eae9975c00770b5e985218`。两份新片段均从同一 live 消费入口进入，不依赖上一轮 KITTI 04。D 逐帧把导出局部相机位姿变回源世界系，并与 B 的 cam2world 比对，两段最大矩阵元素误差均为 0，独立运动真值未提供。C 固定 `614d709d587b3c4b0e589e8e94dce9ebe4ac0c9f`，每个目标仅评测早于其 RGB 和深度曝光的最近已发布地图。E 固定 `77ef8577551aafff98ece7505a8d54e1e36a2731`，实际加载两份完整会话至 live 和最终快照身份，分别读到 41 与 96 个原片。AZIMUT 同样跑过 C 的 49 帧留出，344,218 个共同支持像素上的 MAE 为 0.193 m。点数、覆盖及误差随历史快照变化，不把未知区域计入 MAE。[KITTI 截止、哈希与逐帧误差](kitti.json) · [室外机器人](outdoor.json)

KITTI 的四相机与激光、OXTS 共同时间窗为 5.155388179 秒，CAM02 曝光跨度 5.171943424 秒。建图用 CAM02 彩色图和投影后的最近激光光轴深度。B 使用标定和同号 OXTS，无逐点运动去畸变。第 50 次 RGB 曝光早于对应 OXTS；旧消费路径会把最后时刻标成 1317042510139874304，新入口按 B 的就绪时间发布为 **1317042510149705771**，相差 9.831467 ms。原始曝光时钟保留在时间线。D 检查收据和校验过的 chunk 的就绪时刻及传感器时钟域，再把可用时刻绑定到快照 ID 和重试指纹。源建图/留出索引为 `d6c0684354e2ee4b7bb3bb1a64e1a870dec5383997e394a2f90d52758d49cfba` / `f5bae12c617ef7e9d64142a470ebad7d54cfba3fc9a8998f60bd7d78dd5cbdea`。交换包 SHA-256 为 `c0f02192d8f03266cae9a4bc5895ab4145b5aa2aad6ddaaa184ed7e8f2065112`。[KITTI 来源与许可](KITTI-NOTICE.txt) · [时间、标定、源 SHA](kitti-source.json)

室外双目来自独立的 IntRoLab 官方 stereo_outdoorA ROS 示例，取录包第 172–187 秒，实际跨度 14.873282 秒。左右 Bayer 相机共享硬件曝光时间，标定基线 0.119692 m；B 根据左右一致视差计算深度，用米制双目视觉里程计估算位姿，视觉路径长 7.319 m。留出只用于评测。B 建图/留出索引为 `178a03761b469d8525e24354d0ddbb03af8b08c9e339271830ad75b5dd50c840` / `6beed7003fa244d51f84ac89c6ea168407e7f0c55f05f43c60da94b72cc61467`。ROS 软件为 BSD-3-Clause，示例媒体未单列再分发许可，米制 PLY/SPZ、原片与视频在私有目录生成。[官方示例](https://github.com/introlab/rtabmap_ros/releases/tag/0.23.13) · [B 文件与几何诊断](outdoor-source.json)

### 浏览器自动追到最后地图

D 在本机私有 CPU 环境复用了 A `7a0fb763211df4ecdb57269798989a75377a6771` 的同步与浏览器探针、B 固定提交的 watch_latest 和 E 固定提交的默认页面。每次开一个新的浏览器与 D 会话，提前进入实时模式，整段不操作，依次验证末快照身份、最后原片 az3-0246 的解码 RGBA 哈希、几何可见像素变化和零外部资源错误。窗口 800×560、dpr=.35，使用 Chromium 软件 WebGL。每一行的一次值对应不同的完整回放。D 发出最后确认后至浏览器证明几何可见为 6.328–14.344 秒；云 CPU 上这部分仍占主要尾延迟。[每次绝对单调时钟、状态、像素与哈希](display.json)

| 单向延迟 | 自动末图通过 | 从 B 开始发布到浏览器末图，秒 | 单独计时的完整命令到末图，秒 |
|---|---:|---|---:|
| 0 ms | 4/4 | 42.713、41.455、38.796、38.117 | 41.327 |
| 2,000 ms | 3/3 | 42.088、38.679、46.587 | 49.486 |

完整命令从已准备的建图输入和前端依赖开始，包含启动固定程序、服务器、浏览器、B 准备和播放到末帧可见的墙钟；原始 ROS 包首次下载与入库另计。两次带完整计时的试验，单从启动 B 生产进程至画面完成分别用 38.539 和 46.882 秒。浏览器参与时 D 也与渲染器竞争 CPU，单次末批清空最高 1.565 秒。浏览器读回证明在软件渲染环境执行，实机 GPU 时延未测。

### 复跑命令

在 D 成果检出根目录运行。Python、NumPy、Pillow 用于 D 建图；B 的 ROS 输入另需 rosbags，室外双目需 OpenCV。观测与留出从 B 的同一个固定提交分别生成。公开数据入库、KITTI 与室外机器人的独立复跑命令在 [HANDOFF.md](HANDOFF.md)。

```bash
w=$(mktemp -d)
b=38f209164a8915bd48eae9975c00770b5e985218
git fetch --no-tags origin "$b"
mkdir "$w/b"
git archive "$b" cfsd/sensors | tar -xC "$w/b"
python -m venv --system-site-packages "$w/venv"
source "$w/venv/bin/activate"
python -m pip install -r "$w/b/cfsd/sensors/requirements-bag.txt" opencv-python-headless
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
PYTHONPATH="$w/b:$PWD" python -m cfsd.sensors.robot_capture --output "$w/robot"
PYTHONPATH="$w/b:$PWD" python -m cfsd.sensors.capture_prefix --observed "$w/robot/observed" --evaluation "$w/robot/evaluation" --output "$w/prefix"
bash cfsd/geometry/round6_replay.sh "$w/prefix/observed" "$w/short" 0 warm
for delay in 0 2000; do
    for mode in cold warm; do
        bash cfsd/geometry/round6_replay.sh "$w/robot/observed" "$w/az-$delay-$mode" "$delay" "$mode"
        python -m cfsd.geometry.tests.round6_evidence "$w/az-$delay-$mode" "$w/$delay-$mode.json"
    done
done
python -m cfsd.geometry.tests.round6_parity "$w/az-0-cold/live" "$w/az-0-warm/live" "$w/parity.json"
```

最小 5 秒真实前缀实测 33 批，D 从 B 开始播放至最终完整地图 5.040 秒，末批清空 98 ms。[前缀逐批记录](prefix.json)

```bash
# E/C 读取与留出评估；将输入目录换为 kitti、outdoor 即可使用相同入口。
for spec in 'E 77ef8577551aafff98ece7505a8d54e1e36a2731 cfsd/viewer' 'C 614d709d587b3c4b0e589e8e94dce9ebe4ac0c9f cfsd/enhance'; do
    read -r letter sha dir <<< "$spec"
    git fetch --no-tags origin "$sha"
    mkdir "$w/$letter"
    git archive "$sha" "$dir" | tar -xC "$w/$letter"
done
PYTHONPATH="$w/C:$w/E:$PWD" python -m cfsd.geometry.tests.round6_evidence "$w/az-0-warm" "$w/peers.json" --source "$w/robot"

# A 原参数消费端对照，使用完全相同的 B 实测批间隔。
old=2ad89090f37d74dcb78c8d156aba5e3011bd09dd
mkdir "$w/old"
git archive "$old" cfsd/geometry rv tools/export_web3d.py | tar -xC "$w/old"
for mode in legacy packed warm; do
    root="$w/old"; if [ "$mode" = warm ]; then root="$PWD"; fi
    PYTHONPATH="$root" python cfsd/geometry/tests/round6_legacy.py "$w/az-0-cold/feed" "$w/former-$mode" "$mode" "$w/former-$mode.json"
done

# 真实端到端。需 /usr/bin/chromium 和 Python playwright。
python -m pip install playwright
npm install --prefix "$w/js" --no-audit --no-fund --ignore-scripts three@0.180.0 @sparkjsdev/spark@2.4.0
for delay in 0 2000; do
    bash cfsd/geometry/round6_browser.sh "$w/robot/observed" "$w/browser-$delay" "$w/js/node_modules" "$delay"
done
python -m cfsd.geometry.tests.round6_display "$w/display.json" "$w/browser-0" "$w/browser-2000"
python -m unittest discover -s cfsd/geometry/tests
```

### 失败、边界与仍待实测项

- 新增两个独立室外采集，只有 KITTI 段是实车道路。未取得第二个独立实车道路段或 10–30 秒的实车道路窗。B 记录 nuScenes 站点请求 `curl -fsSI --max-time 10 https://www.nuscenes.org/nuscenes` 返回 `curl: (22) The requested URL returned error: 403`。14.87 秒样例为室外移动机器人，未对其断言实车道路效果。KITTI 的近远景 12 万点额外分配实验未做。[B 数据访问证据](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/38f209164a8915bd48eae9975c00770b5e985218/reports/DIY-B/round6/logs/candidate-access.txt)
- 真实 KITTI 首批激光比首个 CAM02 曝光早 10.615950 ms。直接按第一张 RGB 起算曾触发 `observation precedes session origin`；B 的固定包已经保留最早测量原点。旧消费器只从 RGB/深度得出地图截止，也会比所用 OXTS 早。D 现场复核三个快照的发布时钟并保留原片时钟，不对未知区作补全。[B 初次失败原文](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/38f209164a8915bd48eae9975c00770b5e985218/reports/DIY-B/round6/logs/kitti-first-error.txt)
- 上述七次默认页面实跑没有超时，均通过终图像素与末原片校验。B 另有 quiet 模式 95 秒未满足可见几何条件的失败记录；本次 D 的计数只覆盖默认页面。个人设备的 Isaac 原始采集、硬件图形时延与 GPU 推理仍待实测，建议在同一时钟分别记录末批可读、D 发布、实际末帧呈现。[B 的 quiet 失败日志](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/38f209164a8915bd48eae9975c00770b5e985218/reports/DIY-B/round6/logs/quiet-timeout.txt)
- 干净检出通过 16 项测试，重新封装的道路几何交换包 SHA-256 与发布文件相同。部署侧可继续默认冷导出，也可按复跑命令显式选 warm。此次结果保留米制地图和历史索引供下游按固定 SHA 读取。
