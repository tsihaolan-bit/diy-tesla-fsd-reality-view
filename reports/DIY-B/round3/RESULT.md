# DIY-P0-B-003 · Agent B 第三轮结果

交付了个人 Isaac ROS 2 最小采集方案、CPU 离线转换器和前向 5 秒 Rig。第二轮合成数据的同路 5 秒与 30 秒通过 B→D→E，程序合成的 ROS 2 SQLite 协议包也通过 B→D。真实 Isaac 录包尚未获准提供，640×480 实采、个人机 ROS Bridge 和真实采集时延待测。

- 任务 v3.0，固定任务单 `073d19070ceb23b87b507da9173b09758fc4f9a8`，2026-12-01 22:42:41 UTC+08 发布。开发基线 `22defd75b53ae9251b6a07d4a6e7f05f394b2a16`，成果分支 `exec/diy-b-sensors`。 [任务单](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/073d19070ceb23b87b507da9173b09758fc4f9a8/tasks/TASK.md)
- 首次先行交接 `bc5b21b94b1dcf8b485353845413906d14172e02` 已推送，含采集命令和第二轮小样 CPU 验证。实现与首批 Rig 发布提交 `35ec2f605d2ca24ec50f1bf135a9f81bd6f6386a` 已推送。最终交付以本报告所在提交为准，核对命令见末节。 [先行交接](HANDOFF.md)
- 私有 CPU 环境为 AMD EPYC 9V74，5 个可见 CPU，计算库一线程。Python 3.12.14、NumPy 2.3.5、Pillow 13.0.0、rosbags 0.11.3、ruamel.yaml 0.19.1。使用已有私有包环境。E 读取原私有依赖 Three.js 0.180.0 与 Spark 2.4.0。 [许可与来源](../../../cfsd/sensors/NOTICE)

## 1. 验收

| 项目 | 状态 | 实际证据 |
|---|---|---|
| 本机最小录制方案、话题、配置、墙钟与目录契约可独立检查 | 实测 | CPU 已执行 `isaac_record --plan`，输出 6 个观察话题、类型和命令。提供 SQLite 的实际启动入口及静态 QoS。 [本机采集指令](HANDOFF.md) |
| 同路线目录 5 秒与 30 秒，前向 RGB-D 读入 Rig，实现单相机有效批次 | 合成实测 | 64×40、每路名义 10 Hz。前向 5 秒 **50** 批，整段 **293** 批，原版 loader 同数。短片的 50 张曝光逐项等于整段前缀。整段测到一个 800 ms 曝光缺口，对应预置 7 个缺帧。首末 RGB 与身份写在每包 evidence。 |
| 读取 ROS 2 bag 的 `/clock`、TF/静态外参和 PoseStamped，处理单位与跳时 | 合成协议实测 | 两种入口各写读 **43** 条实际 ROS 2 CDR 消息，各给 4 个前向批次与 4 张留出侧视。覆盖非零外参、RDF/RUB 换基、米制射线距离、毫米 Z、9 条时钟消息及一次停滞。 |
| TF、时钟、深度及多机错时负例 | 实测 | 静态 TF 冲突、循环、左手、过期或未来样本测试通过。时钟重置、错误深度单位、33 ms 错时均退出 1。45 ms 延迟深度被剔除，4 个 RGB 批次保留。历史回归共 **31 项通过**。 [单测日志](unit_tests.txt) · [原始 CPU 日志](cpu_checks.txt) |
| 留出相机与建图隔离，保存曝光、时钟、标定和来源 | 合成实测 | left 的原片、内外参和曝光放入 `evaluation/`。短片/整段评测各 50/300 张，建图 Rig 只有 front。首批 ZIP 只含映射 Rig 与批次索引。校验器检测被修改的任一资产。 |
| D 首块与整段，E 读实际 B/D 产物 | 合成跨组实测 | D 的 5 秒/30 秒各接受 50/293 张，导出 **2/7** 个快照。E 离线入口逐项核对所有 front 曝光身份与时钟，并读入同数几何。协议包经过 D 生成含 **1,160** 点的首块。 [跨组证据](cross_check.json) |
| 实际 Isaac ROS Bridge 录制、640×480 检核、真实源钟/墙钟、E 浏览器像素和 A 黑盒 | 待测 | 无获准真实录包。Cloud 中尝试 `ros2 version` 得到 `/bin/bash: line 8: ros2: command not found`。离线 bag 使用实际 ROS 序列化，像素和时间为程序合成。E 本组实测范围为 `--offline --inspect`。 |
| 保护源码、历史材料及冻结底座 | 实测 | 本轮只写两处授权目录。前两轮报告和原版通过 Git 差异比对，冻结校验为 251 文件、0 问题。 [本轮文件清单](FILES.txt) |

## 2. 索引、哈希和跨组版本

所有目录证据来自同一第二轮源，种子 42002，原输入 `SHA256SUMS` 的 SHA-256 为 `1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad`。完整段前向首末曝光相差 29.9 s，5 秒前缀首末相差 4.9 s。输入为程序合成。

| 产物 | SHA-256 |
|---|---|
| 5 秒完整 episode 根清单 | `657bdf972dc2d3c316276279c22feaa51df722dcd0cc300bc09b7257b4d1147d` |
| 30 秒完整 episode 根清单 | `278d316fa471ba81474a24cf36255043f07d271331b9cff872ac55f0aad324ab` |
| 5 秒 D 所读 observations.json | `120edaceaf4f613f79ba45bc3ab5762ee778d8febd0056e19272762af21233dd` |
| 30 秒 D 所读 observations.json | `68793c8d7977ec251672ed59178829e3093e24aeef5b96677030bcc16249dd9e` |
| 5 秒 D Web 索引 | `7d535df19127779fa409fa2960751f6b4e71116f2a8bdf28732104a7b2aeb12e` |
| 30 秒 D Web 索引 | `4725e9c0e1379299a2a5fc07977ea66f3e8b755b4e0e0fcb8f33a0ba46102a93` |
| 5 秒前向 Rig ZIP | `d55374b18bf87788ea693b5488361e3f1bbf2dcc57b002cd40503bbd30538d48` |
| 合成 TF 协议输入身份 / episode 根清单 | `cd699994150a1e3d000dad555bf407091d0260ef571fc8a69d48136647873520` / `e8c2d7edc6dc4516aa915432afb688463249deeac6b1e474146cd44b39cdfb6b` |
| 合成 PoseStamped 协议输入身份 / episode 根清单 | `e3f3346cfbe662be46c37dc3daee0e2244b4b5421d082e686fb07bcbb5625a08` / `992ce282bfac9646a376adf31f1cc45b4eabefeccb3946cc2d7a66df424dcf37` |

- **D**。先以 `ebb94d5e79329c910cc65648a30dcd8efd1c0d37` 消费 B 5 秒首批，`front-0000` 产生 1,690 点。终验读取 B 工作版本 `35ec2f605d2ca24ec50f1bf135a9f81bd6f6386a` 生成的 5 秒、30 秒和协议包，使用 D 已发布的 `4ad0eb2d528f57125785a9fcdfec70d8d25d2090`。
- **E**。先用 `c10743b4388245658ba8ce3064288d090a29bca8` 读取 D 首块和本组 5 秒 Rig。终验使用 E 已发布的 `d2f7181b50caf15295b6fa02a1705890dc443746`，检查与 D 对应的 2/7 个快照及 50/293 个曝光时刻。输入哈希相同，每个时刻只引用 front。 [曝光核对](cross_check.json)
- **模拟与边界**。协议包注入一段 400,000,000 ns receipt 间隔，源仿真钟无前进。采集墙钟明确标为注入。实际 Isaac bag 转换要求录包版本、墙钟和配置哈希。模拟真值姿态或模拟里程计的来源由配置保留。场景 USD、网格和评测原片路径不传给 D。

## 3. 分段耗时与恢复记录

单次实测，64×40、私有 CPU、新进程和新输出，系统文件缓存未控制。E 计时范围是本地索引，没有测网络、浏览器绘制或推理。 [原始输出](cpu_checks.txt)

| 输入 | B 转换进程 | D 首块内部事件 | D 建图/导出进程合计 | E 离线索引 |
|---|---:|---:|---:|---:|
| 5 秒，50 曝光 | 0.621 s | 118.543772 ms | 0.724 s | 0.062 s |
| 30 秒，293 曝光 | 2.234 s | 123.806688 ms | 4.955 s | 0.090 s |
| 合成 ROS 2 TF bag，4 映射曝光 | 0.349 s | 124.295159 ms | 0.234 s（仅首块） | 未做 |
| 合成 ROS 2 PoseStamped bag，4 映射曝光 | 0.311 s | 未做 | 未做 | 未做 |

开发时将原光学 frame 加到输出后首次测试报 `NameError: name 'optical' is not defined`。改用实际配置的 frame 字段，重跑 31 项均通过。计划内负例的原始报错保留在 CPU 日志，包括重置的纳秒值、深度单位冲突及双相机准入拒绝。

## 4. 复跑命令

从本成果分支根目录执行，向 D 分发首批 ZIP 或复建整段。 [5 秒 Rig ZIP](first-5s-rig.zip) · [完整配置说明](../../../cfsd/sensors/ROUND3.md)

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=
work=$(mktemp -d)
unzip -q reports/DIY-B/round3/first-5s-rig.zip -d "$work/first"
(cd "$work/first/rig" && sha256sum -c SHA256SUMS --status)
python -B -m cfsd.sensors validate-recording --data "$work/first/rig"

python -m cfsd.sensors.capture_sequence --variant full --seed 42002 --output "$work/raw"
(cd "$work/raw" && sha256sum -c SHA256SUMS --status && sha256sum SHA256SUMS)
for sec in 5 30; do
  python -m cfsd.sensors.isaac_convert --input "$work/raw" --seconds "$sec" \
    --holdout-camera left --output "$work/prepared-$sec"
  python -m cfsd.sensors.isaac_convert --verify "$work/prepared-$sec"
done

python -m venv "$work/bag-venv"
cpu="$work/bag-venv/bin/python"
"$cpu" -m pip install -r cfsd/sensors/requirements-bag.txt
"$cpu" -m cfsd.sensors.isaac_protocol --input "$work/raw" --output "$work/example-bag"
"$cpu" -m cfsd.sensors.isaac_convert --format bag --input "$work/example-bag" \
  --seconds 5 --output "$work/converted-bag"
"$cpu" -m cfsd.sensors.isaac_convert --verify "$work/converted-bag"
"$cpu" -m unittest discover -s cfsd/sensors/tests -v

d=4ad0eb2d528f57125785a9fcdfec70d8d25d2090
e=d2f7181b50caf15295b6fa02a1705890dc443746
git fetch --depth=1 --filter=blob:none origin "$d" "$e"
mkdir "$work/d" "$work/e" "$work/node"
git archive "$d" cfsd/geometry tools/export_web3d.py | tar --exclude='*/__pycache__/*' -x -C "$work/d"
git archive "$e" cfsd/viewer viewer/viewer3d.html | tar -x -C "$work/e"
npm install --prefix "$work/node" --cache "$work/npm-cache" --no-audit --no-fund --ignore-scripts \
  three@0.180.0 @sparkjsdev/spark@2.4.0
PYTHONPATH="$work/d:$PWD" python -m cfsd.geometry.stream "$work/prepared-5/rig/observations.json" \
  "$work/d5" --duration-s 5 --at-seconds 5
PYTHONPATH="$work/d:$PWD" python -m cfsd.geometry.stream "$work/prepared-30/rig/observations.json" \
  "$work/d30" --duration-s 30 --at-seconds 5 12.5 18 30
PYTHONPATH="$work/e" python -m cfsd.viewer.serve --offline \
  --b-capture "$work/prepared-30/rig" --d-export "$work/d30" --deps "$work/node/node_modules" --inspect
```

```bash
base=22defd75b53ae9251b6a07d4a6e7f05f394b2a16
git log --format='%H %s' "$base"..HEAD
git diff --check "$base" HEAD
git diff --name-status "$base" HEAD
git diff --name-status f85a15bfb09632c1699358f60fde584cc8795bbe HEAD
git diff --exit-code "$base" HEAD -- rv/ tools/ viewer/ reports/DIY-B/RESULT.md reports/DIY-B/round2
python -B /workspace/scratch/nvs-b-sensors/tools/check_base_hashes.py
git rev-parse HEAD
git ls-remote --heads origin refs/heads/exec/diy-b-sensors
```
