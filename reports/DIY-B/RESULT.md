# DIY-P0-B-001 · Agent B 结果

我交付了 DIY 相机 Rig 适配器、传感器旁路元数据、旧结果映射和 D/E 可下载的小样。单目、自定义双相机和两份旧样例都通过原版 `load_rig`，同一份旧 B 点云实际由本轮 D 构建并导出两个 SPZ 快照。真实车辆标定、ROS/Isaac 在线采集、本轮 E 前端与 GPU 路径仍待验证。

- 任务版本 v1.0。正式发布提交 `3e24e629914138e29f1384194f7ffb939293d668`。 [固定任务单](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/3e24e629914138e29f1384194f7ffb939293d668/tasks/TASK.md)
- 开发基线 `f85a15bfb09632c1699358f60fde584cc8795bbe`。成果分支 `exec/diy-b-sensors`。实现及样例提交 `176011a73747cc37c7cc3b3e024b8fffb1bab6f1`，第二个提交为本报告和验收证据。报告提交 SHA 可通过第 4 节核对。
- Codex Cloud 私有工作区。Python 3.12.14、NumPy 2.3.5、Pillow 13.0.0、FFmpeg 7.1.5、Node v24.22.3。生成旧 B 样例使用已有 jsonschema 4.26.0。测试串行，模块依赖声明在本组目录，实测沿用环境已有包。

## 1. 任务记账

| 事件 | 状态和证据 |
|---|---|
| 发布 | 2026-12-01 17:35:36 UTC+08，`taskB` 发布 v1.0 固定提交。 |
| 领取 | 2026-12-01 17:41 UTC+08，聊天回报 Agent B、Task ID、版本、开发基线、成果分支。 |
| 开工 | 2026-12-01 17:42 UTC+08，在独立稀疏 checkout 从固定基线建立成果分支。 |
| 交付 | 2026-12-01 18:01:37 UTC+08，首个实现和小样提交。报告提交及远端核对以本报告所在提交和第 4 节命令为准。 |
| 审核 | MAINLINE 待审核。 |

## 2. 验收

| 验收项 | 状态 | 证据 |
|---|---|---|
| 原版入口读取缺深度单目与非 AV2 双相机 Rig | PASS | 原版 `load_rig` 实际返回单目 2 张、双目 4 张，分别有 2 个 master 帧。 |
| 重建只读旧 B 与旧 D 样例并实际调用原版 loader | PASS | 旧 B 返回 2 帧与 2 个 master，旧 D 返回 3 帧与 3 个 master。 |
| 深度单位、哨兵、有效区，非单位外参与点云 ID、轴、外参 | PASS | 14 项单测包括 2500 mm 与 2.5 m 同点、已知平移、LiDAR XYZ 与姿态联动、无命中射线和掩码。 |
| 错时、未来观测、缺相机、非法矩阵、冲突 | PASS | 测试在资源读取前过滤错时和未来帧。缺相机、左手矩阵、RGB 或时钟冲突拒绝。 |
| 空间原点、精确时间可逆，JavaScript 不丢纳秒 | PASS | `load_rig` 姿态恢复到原始值，Node `BigInt` 通过 107,000,001 ns 往返。 |
| 旧 B 同一份样例通过 D 的真实消费入口，双方测试半像素 | PASS | 旧 D CLI 渲染成功。本轮 D 的 `build/export` 实际写入两个 SPZ 快照。三方已知点回投像素列 3、行 2，深度 2.5 m。 |
| 对 A 错误对象、C/D/E 时钟、视频与 PNG 掩码做确定映射 | PASS | A 固定形状 fixture，旧 D 与旧 E 的实际结果，本轮 C 的实际样例，MP4 实际解码并检测错 PTS/帧数。 |
| D/E 可复现样例和运行命令 | PASS | 16,971 字节 ZIP，解包重跑原版 loader 与规范结果校验。 [交接 ZIP](diy-b-sample.zip) · [模块说明](../../cfsd/sensors/README.md) |
| 实车采集和标定、ROS/Isaac 在线、本轮 E 前端、GPU | 未做 | CPU 范围。本轮 E 前端未参与这次接口复验，旧 E 的原始 fixture 已实际验证。 |
| 冻结底座、允许路径、原版核心及环境范围核验 | PASS | 上轮底座原工具分别核对 251 个文件，0 个问题。完整 Git diff 仅列本组两个目录的新增文件。[完整文件列表](FILES.txt) |

## 3. 实测和边界

- **本机实测**。单目和自定义双相机同时通过包验证器与原版 loader。非零空间原点为 `[1012.5, -75.0, 2.0]`，时间原点为 `1799999998993000123`，最后保留采样为 `1799999999100000124`。JavaScript 保持两者的精确差。D 的本轮输出保留同一传感器 ID `synthetic_lidar`，静态点初始化为 1,749 和 11,909。两代 D 加 B 的已知点数值在 1e-10 m 容差内一致。 [CPU 原始输出](cpu_checks.txt)
- **本机跨组实测**。旧 D 结果读入两个旧样例，旧 B 输入的目标支持像素为 235,586。新 D 读取旧 B 的规范 Rig 与 `observations.json`，由其原版 SPZ 入口导出。新 C 发布样例读取同一采集时钟、独立 Unix 完成时钟，区分 1,409 个修复像素与 87 个补全像素。旧 E 配置实际经其生成器运行，规范化保留完成时间/时钟双 null。新 A 实际执行器与本轮 E 前端未接入，A 的错误处理使用与其已发布代码一致的 fixture。
- **坐标与兼容选择**。原版 Rig 使用整数像素中心并写本地 FLU 位姿。时间原点和世界转换保存在 sidecar，位姿可恢复。旧 D 使用旧兼容字面值 `lidar`，输入文件真实 ID、原始点轴和外参同步保存。本轮 D 使用实际 ID。只有输出坐标满足 D 的 RGB 位姿约定时才交给本轮 D，其他 LiDAR 帧的采集位姿与点仍在规范 sidecar，D 桥明确记录原因。合成源的相机支架由本样例定义，现实数据必须提交真实已测标定。
- **引用的上游实测**。旧 B 报告已验证 CPU StreetNVS loader 读取 49 帧。本轮独立运行使用 RGB Rig 入口，旧 StreetNVS 编码为可选。 [旧 B 报告](https://github.com/tsihaolan-bit/Challenger_localVLM/blob/bc3be80510dbdc7de5f8258ca005e6766d3e54e9/reports/NVS-B/RESULT.md)
- **推断及未验证**。ROS/Isaac 参考中 `/odom`、RGB 和带时间的 PointCloud2 可供后续采集接入。实车硬件、实际回波外参、在线同步精度、全套浏览器联调、真实渲染质量与 GPU 性能均未测。当前点云、几何渲染和画质增强样例均属历史合成观测。

样例 ZIP 含 `single-rig`、`multi-rig`、`multi-rig/view` 及同一已知点答案。ZIP SHA256 为 `12f28c9716b6325eb216a2098dd0392e5dafe674bebcf61c732d0d62c71ca92f`。ZIP 内资源来自合成生成器，由 `unzip -t` 和解包后的读取命令验过。

## 4. 复现命令与固定版本

| 输入 | 固定提交及使用范围 |
|---|---|
| DIY 原版库 | `f85a15bfb09632c1699358f60fde584cc8795bbe` 的 `rv/sources.py`、`rv/geom.py`；D 另外调用该基线的 SPZ exporter。 |
| 旧 B / D / E | `bc3be80510dbdc7de5f8258ca005e6766d3e54e9` 的 `nvs/sensors`，`8cdcacfd565d48ca2f9e48249c805174a64095dc` 的 `nvs/geometry`，`81ef396808d1e64e6da3e4cce1fd95c9b4fa211f` 的 `nvs/demo/fixture.py`，均为 Challenger_localVLM 的只读输入。 |
| 旧 A / C | `ba25930562984e1fb95b7aada60d74195d357267` 和 `7407aa5d2149adcb812543d843635cff7bb9506a` 中的错误和时钟字段，按同形状本地 fixture 验证。 |
| 本轮 D / C | `f7abdefdb0f62c83252b9c1f98ac3263e2da1582` 的 `cfsd/geometry`，`8c0647298e7034b1c19bebc752c3a9063580cfed` 的 `reports/DIY-C/sample`。 |

```bash
# 以报告中的 SHA 为准。以下 git archive 从独立的只读对象库提取源码。
W=/workspace/scratch/diy-b
mkdir -p "$W"/{legacy-d,legacy-e,diy-d,diy-c}
git -C "$W/legacy" archive 8cdcacfd565d48ca2f9e48249c805174a64095dc nvs/geometry | tar -x -C "$W/legacy-d"
git -C "$W/legacy" archive 81ef396808d1e64e6da3e4cce1fd95c9b4fa211f nvs/demo/fixture.py | tar -x -C "$W/legacy-e"
git -C "$W/diy" archive f7abdefdb0f62c83252b9c1f98ac3263e2da1582 cfsd/geometry tools/export_web3d.py | tar -x -C "$W/diy-d"
git -C "$W/diy" archive 8c0647298e7034b1c19bebc752c3a9063580cfed reports/DIY-C/sample | tar -x -C "$W/diy-c"

cd "$W/diy"
set -o pipefail
bash cfsd/sensors/tests/check_integration.sh "$W/verified-repeat" /workspace/scratch/nvs-b-sensors \
  "$W/legacy-d" "$W/diy-d" "$W/diy-c/reports/DIY-C/sample" "$W/legacy-e"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=
unzip -t reports/DIY-B/diy-b-sample.zip
sample=$(mktemp -d)
unzip -q reports/DIY-B/diy-b-sample.zip -d "$sample"
python -m cfsd.sensors validate-capture --data "$sample/single-rig" --load-rig
python -m cfsd.sensors validate-capture --data "$sample/multi-rig" --load-rig
python -m cfsd.sensors validate-result --result "$sample/multi-rig/view/view_result.json" --snapshot "$sample/multi-rig/snapshot.json"
PYTHONPATH="$W/diy-d:$PWD" python -m cfsd.geometry build "$sample/multi-rig/observations.json" "$sample/d-build"
PYTHONPATH="$W/diy-d:$PWD" python -m cfsd.geometry export "$sample/d-build" "$sample/d-web"
python /workspace/scratch/nvs-b-sensors/tools/check_base_hashes.py

base=f85a15bfb09632c1699358f60fde584cc8795bbe
git log --format='%H %s' "$base"..HEAD
git diff --check "$base" HEAD
git diff --name-status "$base" HEAD
git diff --exit-code "$base" HEAD -- rv/ tools/ viewer/ pyproject.toml LICENSE NOTICE
GIT_TERMINAL_PROMPT=0 git push --dry-run --porcelain origin HEAD:refs/heads/exec/diy-b-sensors
GIT_TERMINAL_PROMPT=0 git push --porcelain origin HEAD:refs/heads/exec/diy-b-sensors
git rev-parse HEAD
git ls-remote --heads origin refs/heads/exec/diy-b-sensors
```

固定证据中没有阻塞交付的失败命令。契约拒绝、时间不匹配和非法矩阵为预期的负例，均通过断言。本轮从同一开发基线新增代码、文档、测试、日志和小样，原版 LICENSE/NOTICE 和资产条款保留在源仓库。 [模块 NOTICE](../../cfsd/sensors/NOTICE) · [完整 diff 文件清单](FILES.txt)
