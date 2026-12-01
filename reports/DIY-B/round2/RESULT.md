# DIY-P0-B-002 · Agent B 第二轮结果

交付了 30 秒双相机录制、严格同步准入、独立传感器诊断以及离线 ROS 2 bag 回环。目录序列由原版 loader 读出 293 个同步组，同一数据实际通过本轮 D 的建图和 SPZ 导出，再由本轮 E 的离线回放入口核对原片、来源和坐标。真实传感器标定、真时钟对齐、浏览器交互渲染、GPU 推理及实车控制均未测。

- 任务 v2.0，发布提交 `83dd56f44c75ed7c136952912a00be474972b8b3`。本轮基线 `53a8dea4ff63d9538ea22c1a03e803792a5731b9`，成果分支 `exec/diy-b-sensors`。 [任务单](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/83dd56f44c75ed7c136952912a00be474972b8b3/tasks/TASK.md)
- 首次交接 `23bee7a80ff6e35a035eb8e0d43dc34d2b79660e` 于 2026-12-01 19:29:33 UTC+08 提交并推送。适配器及跨组检查提交为 `042d50156d5b685d25966286765bb8a2873ae8ba`，于 19:43:17 UTC+08 提交并推送。交付 HEAD 包含本报告和证据，远端核查命令见末节。
- 任务于 2026-12-01 19:24:36 UTC+08 正式发布。19:26 核对并领取，随后从原成果分支开工。MAINLINE 审核待完成。
- Cloud 私有 CPU，AMD EPYC 9V74，5 个可见 CPU，计算库限制一线程。Python 3.12.14、NumPy 2.3.5、Pillow 13.0.0、Node v24.22.3。可选 bag 依赖 `rosbags 0.11.3`、`apsw 3.54.1.0`、`lz4 4.4.5`、`ruamel.yaml 0.19.1` 安装在私有 venv。E 使用私有 npm 目录的 `three@0.180.0` 和 `@sparkjsdev/spark@2.4.0`。 [模块许可记录](../../../cfsd/sensors/NOTICE)

## 1. 验收逐项

| 验收 | 状态 | 原始证据 |
|---|---|---|
| 30 秒、双相机每路名义 10 Hz、转弯／移动遮挡／左视显露／前相机缺帧，附短片与错误时序负例 | PASS | 300 个采样槽，保留 front 293、left 300，前相机在槽 125–131 缺帧。3 秒短片的 53 个曝光及其 111 个资源与整段逐字节一致。固定种子 42002，评估标注和未遮挡深度在源目录之外。 [交接说明](HANDOFF.md) · [短片 ZIP](short-recording.zip) |
| 单路可读、多路同步、有几何分别输出。7 ms 成组、33 ms 严格退出 2 | PASS | 20 ms 容差对 7 ms 整段得到 293 组、短片 23 组，与原版完全一致。33 ms 诊断包保留 53 个曝光，精确和原版均为零组，严格模式退出 2 且目标不存在。 [CPU 输出](cpu_checks.txt) |
| 20 ms 边界、乱序／重复、缺相机、未来帧、超时或缺失深度，保留 LiDAR 实际名称 | PASS | 19,999,999 ns 接受，20,000,000 与 20,000,001 ns 拒收。分别覆盖缺主相机、逆序输入、重复曝光、越过快照截止及深度超出独立同步窗。LiDAR ID 保留为 `synthetic_lidar_front`。 [22 项测试](unit_tests.txt) |
| 目录与小型 ROS 2 SQLite bag 共用标定、时间、旋转姿态和坐标恢复 | PASS | 写读 35 条 ROS 消息，读回 8 个曝光、8 张毫米深度和 3 段 LiDAR，4 个同步组。比较原始帧身份、RGB 字节、深度、点云及姿态。另造缺 front CameraInfo 和重复乱序 RGB 的 bag，正确记录 1 个缺 topic、1 个重复、1 个乱序，拒掉 5 个曝光，保留 left。 [正常回环诊断](bag_diagnostics.json) · [负例单测](unit_tests.txt) |
| 记录类别、容器和性质独立，保留原始世界及纳秒尾数 | PASS | 同一来源分别标记 `procedural / directory_sequence / synthetic` 和 `procedural / rosbag2_sqlite3 / synthetic`。旧 bag 缺真实性数据时为 `unknown`。Node BigInt 与 Python 对 601 个曝光无损核对，目录和 bag 共享时刻 `1800000010807000123`，尾数为 123 ns。 |
| D 消费公共录制，E 核对 front/left 及来源，三方使用同一个已知点 | PASS | 本轮 D 耗用整段 Rig，生成和回放六个关键快照。另读 D 已发布的整套产物，11 张可用原片的哈希与本 Rig 完全相等，末快照的 593 个源帧身份和纳秒一致。E 实际离线入口得到双路、仅 left、恢复双路三种情况。已知点 `left-0118`、像素 `(32,30)`、深度 5.553 m，D 局部坐标经 E 恢复后与源世界最大分量误差为 4.263256414560601e-13 m。 [跨组证据和 E 用例](cross_check.json) |
| 真实传感器、真时钟、浏览器点击渲染、GPU 或实车控制 | 未做 | 离线联调调用 E 的实际 `--offline --inspect`，浏览器点击、设备外参、实际 TF 或 clock 偏差需在相应环境另测。 |
| 授权目录、上轮报告与冻结底座核对 | PASS | 仅增加/更新 `cfsd/sensors/` 和 `reports/DIY-B/round2/`，首轮报告和原版文件逐字节一致。冻结工具报告 251 个文件、0 个问题。 [本轮完整文件列表](FILES.txt) |

## 2. 共享数据、交接 SHA 与实际范围

| 联调 | 固定输入与分支 SHA | 本机实际执行 |
|---|---|---|
| B → D | B 公共录制生成器 `23bee7a80ff6e35a035eb8e0d43dc34d2b79660e`，严格 Rig 和诊断 `042d50156d5b685d25966286765bb8a2873ae8ba`。D 真实发布 `dd92ce677cd34edb308c7ed59e9aa8e134f2f8a2`。整段数据 SHA-256 `1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad`，口径为输入目录 `SHA256SUMS` 文件。 | 实际 D `build`、`export`、`replay`，本地重建六个快照。再验证 D 发布包的 11 张关键原片与 593 张源帧记录。 |
| B + D → E | 同一 B 适配器 SHA、D 发布 SHA 和整段数据 SHA。E 实际入口的发布 SHA 为 `1002e349ba8542d72f91c9d871a3137b6720bd84`。 | E 离线目录读取发布的 D 缓存和 B Rig。首个截止 front-0000/left-0000，槽 125 仅 left-0125，槽 132 为 front-0132/left-0132。与 B、D 共同验证源世界点。 |
| 先行回归 | B 发布短片 SHA-256 `f1296f5d5c302b0a68b8bc3d146de9f52828d12a476970de5a1ac919a3019da9`。旧 D `f7abdefdb0f62c83252b9c1f98ac3263e2da1582`，D 本轮先行 `82a03ae22b8dcaff94b27e5fd80be695339f0a5c`。 | 先用旧 D 在同一短片生成 53 个逐曝光快照，再用 D 本轮先行入口验证分组、截止检索与 SPZ。 |
| 本机 bag 回环 | 写入的 SQLite 文件 SHA-256 `6dad4873f2973b7edfedaf99633b8e20a56821fefbbc4905c5fe2dfc0ae7cf0d`。读回目录的 `SHA256SUMS` SHA-256 为 `52ad5d4f7b63ceb886a1c50608ff9ba0520f43e05c1770ea1f48016a9f678963`。 | 合成 ROS 2 消息，采集钟域 `diy_b_synthetic_sensor_ns`。receipt 与 header 差 2,345 ns 是回环测试设置。关联使用 header，未推断真实时钟偏移。 |

前两行的 D 和 E 均来自各组真实发布成果。目录和 bag 录制本身是合成模拟。E 用例证明离线识别和来源对接，浏览器画面质量、C/F 推理和网络链路未在本任务测量。旧 `build` 和 `validate-capture` 保持可读用于首轮验收，第二轮使用新增的 `build-recording` 和 `validate-recording`。 [首轮报告](../RESULT.md) · [第二轮接口](../../../cfsd/sensors/ROUND2.md)

## 3. 运行证据与可复现命令

同一台主机每项实测一次，64×40 每相机，整段 593 曝光、六个 D 缓存，短片 53 曝光。采用新进程和新输出，操作系统缓存未控制。生成整段并保存分离评估栅格用 2.755 s，目录适配及准入用 1.793 s，短片适配用 0.257 s。D 建图 6.784 s、SPZ 导出 0.808 s、一次截止索引查询 0.094 s。E 的离线目录加载 0.122 s，包含固定版本依赖的文件检查。这些数字分别来自生成、适配、建图、导出和回放索引，未测网络或推理耗时。 [完整 CPU 输出](cpu_checks.txt)

工作中恢复了三个环境命令错误。初次 `/usr/bin/time ...` 返回 `/bin/bash: line 4: /usr/bin/time: No such file or directory`，改用 Bash `time`。浅克隆更新 D/E 远端跟踪引用返回 `[rejected] ... (non-fast-forward)`，改为直接读取固定 SHA。首次 `npm install --prefix ...` 报 `ENOENT: no such file or directory, mkdir '/home/agent/.npm/_cacache'`，加私有 `--cache` 后成功。开发时旧已知点辅助文件缺 `camera_id` 触发 `KeyError: 'camera_id'`，现在识别其旧格式并按新格式要求源帧往返。E 检查脚本最初错误引用 `originals`，改用其规范输出字段 `cameras`。D 缺前相机条目的 path 为 null，检查器按缺失原片处理并断言它没有有效路径。最终 22 项测试全通过。

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=
work=$(mktemp -d)
for variant in full short skew33; do
  python -m cfsd.sensors.capture_sequence --variant "$variant" --seed 42002 \
    --output "$work/$variant" --truth "$work/$variant-truth"
  (cd "$work/$variant" && sha256sum -c SHA256SUMS --status && sha256sum SHA256SUMS)
done
python -m cfsd.sensors build-recording --manifest "$work/full/capture.json" \
  --calibration "$work/full/calibration.json" --output "$work/full-rig"
python -m cfsd.sensors validate-recording --data "$work/full-rig"
status=0
python -m cfsd.sensors build-recording --manifest "$work/skew33/capture.json" \
  --calibration "$work/skew33/calibration.json" --output "$work/skew33-rejected" || status=$?
test "$status" -eq 2 && test ! -e "$work/skew33-rejected"
python -m cfsd.sensors build-recording --manifest "$work/skew33/capture.json" \
  --calibration "$work/skew33/calibration.json" --output "$work/skew33-diagnostics" --mode diagnostic

python -m venv "$work/bag-env"
cpu="$work/bag-env/bin/python"
"$cpu" -m pip install -r cfsd/sensors/requirements-bag.txt
"$cpu" -m cfsd.sensors.bag write-fixture --manifest "$work/short/capture.json" \
  --calibration "$work/short/calibration.json" --output "$work/bag"
"$cpu" -m cfsd.sensors.bag read --bag "$work/bag/recording" --topics "$work/bag/topics.json" \
  --calibration "$work/bag/calibration.json" --output "$work/bag-read"
"$cpu" -m cfsd.sensors build-recording --manifest "$work/bag-read/capture.json" \
  --calibration "$work/bag-read/calibration.json" --output "$work/bag-rig"
"$cpu" -m cfsd.sensors validate-recording --data "$work/bag-rig"
"$cpu" -m unittest discover -s cfsd/sensors/tests -v

d=dd92ce677cd34edb308c7ed59e9aa8e134f2f8a2
e=1002e349ba8542d72f91c9d871a3137b6720bd84
git fetch --depth=1 --filter=blob:none origin "$d" "$e"
mkdir "$work/d" "$work/e" "$work/npm"
git archive "$d" cfsd/geometry tools/export_web3d.py reports/DIY-D/round2/common-full | tar -x -C "$work/d"
git archive "$e" cfsd/viewer viewer/viewer3d.html | tar -x -C "$work/e"
npm install --prefix "$work/npm" --cache "$work/npm-cache" --no-audit --no-fund --ignore-scripts three@0.180.0 @sparkjsdev/spark@2.4.0
PYTHONPATH="$work/d:$PWD" python -m cfsd.geometry build "$work/full-rig/observations.json" \
  "$work/d-rebuilt/build" --front-camera front --require-sync --key-every 100 --voxel .12 --conservative
PYTHONPATH="$work/d:$PWD" python -m cfsd.geometry export "$work/d-rebuilt/build" "$work/d-rebuilt/web"
PYTHONPATH="$work/d:$PWD" python -m cfsd.geometry replay "$work/d-rebuilt/web" --at-ns 1800000011507000123
d_output="$work/d/reports/DIY-D/round2/common-full"
PYTHONPATH="$work/e" python -m cfsd.viewer.serve --d-export "$d_output" --b-capture "$work/full-rig" \
  --deps "$work/npm/node_modules" --offline --inspect > "$work/e-catalog.json"
python -m cfsd.sensors.tests.round2_cross --recording "$work/full" --rig "$work/full-rig" \
  --d-checkout "$work/d" --d-export "$d_output" --e-catalog "$work/e-catalog.json"
```

发布前复核了上轮冻结底座与 Git diff。累计差异相对 DIY 原版 `f85a15bfb09632c1699358f60fde584cc8795bbe` 仅在 Agent B 授权目录。实际代码运行版本和全部输出见 [CPU 日志](cpu_checks.txt)。

```bash
python -B /workspace/scratch/nvs-b-sensors/tools/check_base_hashes.py
base=53a8dea4ff63d9538ea22c1a03e803792a5731b9
git log --format='%H %s' "$base"..HEAD
git diff --check "$base" HEAD
git diff --name-status "$base" HEAD
git diff --name-status f85a15bfb09632c1699358f60fde584cc8795bbe HEAD
git diff --exit-code "$base" HEAD -- rv/ tools/ assets/ viewer/ pyproject.toml LICENSE NOTICE reports/DIY-B/RESULT.md
git rev-parse HEAD
git ls-remote --heads origin refs/heads/exec/diy-b-sensors
```
