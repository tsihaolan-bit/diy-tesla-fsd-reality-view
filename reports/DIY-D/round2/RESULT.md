# DIY-P0-D-002 · 双相机历史重建与侧视误差

在 B 的 30 秒程序生成记录上，D 实际处理 593 次曝光，生成 300 个采样时刻的相机轨迹和原片清单，以及 6 份可按历史截止时间读取的 SPZ、米制 PLY 和三视角投影。C 读取同一份 D 几何并发布 18 个视图，E 的目录适配器载入侧视图层，F 的独立 CPU 解码器复验了 6/6 个快照。保守遮挡处理降低了有输出像素的误差长尾，但旧场景末帧丢弃了 1,307 个原有支持像素，真实场地精度仍待验证。

[全段回放索引](common-full/web/index.json) · [完整轨迹与原片](common-full/web/trajectory.json) · [几何与 C 投影](common-full/build/index.json) · [短片](common-short/web/index.json) · [交接命令](HANDOFF.md)

## 验收结果

| 验收 | 结论 | 本机证据 |
|---|---|---|
| 旧 96×64 场景同相机、同一评价网格、共同支持集比较 | PASS | 同一份基线深度与独立目标真值，记录逐掩码 SHA、P50/P95、>10 cm 与无表面误报；共同支持区深度逐值相等。[A/B 结果](side.json) |
| 正常、缺前视与错时历史回放 | PASS | 全段 293 个同步组、7 个左相机单例；原始 ID、方向、字节哈希、曝光时刻与可用性逐时刻登记。33 ms 负例严格准入退出 1，诊断回放保留 53 次曝光。[全段轨迹](common-full/web/trajectory.json) · [错时原始错误与回放](common-tests.json) |
| 两条入口恢复同一源世界点 | PASS | left-0118 经 D 和单相机原版 load_rig 均恢复为 (1017.5371185878946, −69.02001696790525, 21.000071428571427) m，与 B 的已知点相差小于 1e-6 m。[实测](common-tests.json) |
| 未来数据及目标真值隔离 | PASS | 改写短片首快照之后 51 张 RGB 及对应深度，首快照 32 个文件字节一致，末快照 PLY 改变。固定旧场景测试删除真值仍能建图。B 评估射线仅由验收脚本在 D 完成建图后调用。[实验](common-tests.json) · [测试日志](unit.log) |
| 至少三个时刻 SPZ、原片、位姿、源清单；C 实读相同投影 | PASS | 6 个全段关键时刻、每时刻 3 视角；C 自行发布的 121 个输入文件哈希与 D 实物一致。[C 输入与视角](c-exchange.json) · [跨组 SHA](peer-versions.json) |
| F 独立读回和 E 图层目录 | PASS | 用 F 原样工具及同一 Niantic 解码器读回静态和动态 SPZ，并与 PLY/NPZ、轨迹、时间线比对。E 原样 Library 载入 6 个侧视条目，缺前视时只显示左机位候选。[F 读回](f-readback.json) · [E 目录核对](peer-versions.json) |
| 实车、真实动态标签、GPU 推理、端到端显示或网络延迟 | 未测 | B 的像素、车辆轨迹和挡板运动均为模拟；D 只做未训练点云初始化。E 在本机验收到目录载入。 |

## 侧视的精度与覆盖代价

![旧场景末次侧视的原始画面、保守输出与弃点分布](side-ab.png)

固定首轮 yard 末帧侧相机、输入和目标射线网格。保守模式只撤销支持：5×5 邻域内至少 3 个明显更近的点，或少于 3 个深度相近的点时标为未知。相近阈值为 max(0.12 m, 0.04 × Z)，所有视角和数据集使用同一规则。拒绝原因图中第 0 位表示近邻遮挡，第 1 位表示孤立，两类可重叠。评价使用光轴 Z，仅在各自与真值配对的像素上计算分位数。

| 末帧侧视（6144 个目标像素） | 有支持 | 真值配对 | P50 (m) | P95 (m) | >10 cm | 无表面误报 | 覆盖率 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 原实现 | 2464 | 2448 | 0.044289 | 1.720141 | 700 | 16 | 40.10% |
| 保守输出 | 1157 | 1153 | 0.026266 | 0.843785 | 215 | 4 | 18.83% |
| 原实现在共同支持区 | 1157 | 1153 | 0.026266 | 0.843785 | 215 | 4 | 18.83% |
| 被弃掉的原支持 | 1307 | 1295 | 0.068124 | 2.551775 | 485 | 12 | 21.27% |

原样本已有 2,442 个真值有表面却没有几何支持的像素。撤销的支持中，1,281 个有较近邻居，53 个孤立；移动体及其两像素邻域原有 91 个 >10 cm 错误，处理后保留 4 个。共同支持区的深度没有改善，收益来自选择性弃点。原始数字、固定输入深度与评价集合的 SHA 见 [side.json](side.json)。

B 记录使用固定侧视请求，评估脚本按各快照实际截止时间，用 B 同一 seed、场景定义和目标相机做独立首交射线。以全段末帧为例，原始 P95 为 6.529802 m，保守输出为 1.686306 m，支持由 1573/2560 降至 531/2560，无表面误报仍有 30 个。短片末帧，体素边长 0.12 m 时保守输出覆盖 290/2560、P95 为 1.738994 m；改为 0.24 m 时降至 118/2560、P95 升至 2.022762 m。更稀疏的点没有带来更高精度。不同挡板遮挡量、两种密度、对照组与实际构建/滤波耗时逐时刻存于 [共同记录评估](common-tests.json)。

## 数据、缓存与限制

- **原片**：以显式 front ID 和标定前向轴选择前相机。只有左片时，timeline 的 front 为 null。每个关键快照的 originals 保存原输入文件字节，全段 web/trajectory.json 另索引全部 593 张原片及每个槽的缺失机位。时间以采集域十进制纳秒传递。Web 时间线保留原版相对秒。未发布快照的时刻通过 replay 查找最近已完成的历史快照，原片仍可按本时刻曝光查看。
- **坐标**：D 在已归零的 B rig 上再减的平移为 (0,0,0)。全段恢复到 survey_demo_flu 的变换为 T_source_world_local，平移为 (1012.5,−75,21) m。选择相机子集会触发 load_rig 再归零；已知点验收先还原这次偏移，再还原源世界。B 的规范 LiDAR 表提供真实传感器 ID 与采样时刻的 T_local_world_lidar；用其采样姿态投到同步曝光。测试包含 5 次稀疏扫描。
- **像素来源**：原片保留相机身份；几何 RGB、支持、已知动态、动态未判定、本批确认、深度均为独立资产。共同记录未提供逐像素动态标签，历史融合可能留下活动挡板残影。所有未标定动态类别的支持区域保守标为运动未判定；空动态 SPZ 表示没有可确认动态点。D 的投影和 source 使用半整数中心，给 C 的 frame.json 明示整数中心 K（主点减 0.5）及世界到相机 T_cw。
- **缓存**：每个采样组都参加增量融合。全段每 100 组、首末和机位可用集合变化时保留快照（组 0、100、125、132、200、299），短片步长 15，共 5 个。快照归档后，export 及 replay 均独立于传感器和真值目录。ReplayIndex 在内存中缓存有序截止时刻，用二分查找；按请求截止前最近已保留的快照返回。较早视图不能借用完整离线末帧地图。
- **性能**：Intel Xeon Platinum 8573C，Python 3.12.14，NumPy 2.3.5，Pillow 13.0.0，BLAS/OMP 单线程。源相机及目标均为 64×40，全段新进程建图 9,958.206 ms，导出 1,353.377 ms；build 与 web 的文件字节数分别为 6,556,262 / 3,526,167。一次新进程缓存回放查找为 161.056 ms；同进程加载索引后 300 次查找 P95 为 0.000306 ms，仅含选中索引项。操作系统页缓存未清空，未测解码显示或网络传输。原始样本和测量边界见 [cost.json](cost.json)。

## 交接记录与来源

任务发布提交 `19405c870b55dd3cab1aa013e68db89bb63d1e8f`，执行者 D，v2.0，本轮开发基线 `f7abdefdb0f62c83252b9c1f98ac3263e2da1582`，成果分支 `exec/diy-d-geometry`。先行包、30 秒共同记录与完整原片缓存分别见 `fe009b7`、`82a03ae`、`dd92ce6`；正式交付 SHA 随聊天回报。首轮报告保留原样，MAINLINE 审核待进行。

| 输入或消费端 | 固定 SHA 与实测范围 |
|---|---|
| B 生成与规范化 | `23bee7a80ff6e35a035eb8e0d43dc34d2b79660e`；seed 42002，full 的 SHA256SUMS 哈希 `1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad`，short 为 `f1296f5d5c302b0a68b8bc3d146de9f52828d12a476970de5a1ac919a3019da9`，skew33 为 `736932b09ed3f5fa60e1f3a061571a57e4ed74011145edd51a437e29a588e3ad`。三个清单逐文件校验通过。 |
| D→C | 已发布 D `82a03ae22b8dcaff94b27e5fd80be695339f0a5c`、已发布 C `c8ab0e80bced526fe03b026e58121e270cfdad6e`。C 自行发布的输入聚合 SHA 为 `5a0cdc497e6a469f40f8ee0ef53fb97330d2fd8d994ae078568dbe16d7f9fb60`。本机使用同版 C 重跑，逐文件检查登记的输入与实际输出。18 个视图中 17 个有 mock 修复、1 个无适用修改；补全为空。 |
| D/C→E | E `1002e349ba8542d72f91c9d871a3137b6720bd84` 真实目录读取器匹配上述 D、C 的身份、坐标与图层。 |
| D→F | F `8a61201396becbf151a2fed089e5a15d12f7ec25` 的原样独立读回使用同一 D 全段包。逐 SPZ SHA、点数、颜色、尺度、位姿、误差均记录于 [f-readback.json](f-readback.json)。 |

B 随后发布正式同步组和准入接口，版本为 `042d50156d5b685d25966286765bb8a2873ae8ba`。用相同原始字节、正式 build-recording 重新规范化全部三档，D 直接读取 sync_groups.json，逐成员核对相机、源帧 ID、rig 索引、曝光时刻、容差和组可用时刻，并保留未匹配曝光。全段正式索引 SHA 记录在 [trajectory.json](common-full/build/trajectory.json) 的 sync 字段。正式索引与首包原版 load_rig 对照得出同样的 293 组；所有用于 C/E/F 联调的逐快照文件及索引保持字节一致。源世界名、可逆变换、程序采集类别和原始记录哈希随 [capture.json](common-full/web/capture.json) 传递。33 ms 负例中 B 的 multi-required 退出 2，D 的 --require-sync 退出 1，均是预期的拒收。B 的实际输出见 [准入日志](b-admission.log)。

原版仓库 Apache-2.0 LICENSE、NOTICE 保留。观测、轨迹及评估真值由 B 程序生成，旧 yard 数据由 D 程序生成，无真实照片、模型或 GLB。本轮仅在私有 /tmp 安装 F 验收所需的 plyfile 1.1.3（GPL-3.0-or-later），使用本机 Node 和 F 指定 Niantic SPZ 解码模块（Niantic MIT，固定上游 d6c6394308a701bf04f02b756c1f964b15b9d673，SHA 见 peer-versions.json）；未将解码器打包。格式化沿用私有 Ruff，无全局依赖变更。原底座哈希检查 `OK: 251 listed files checked, 0 problems`。所有报告数字为本机 CPU 测量或明确标记的合成几何评价。

## 独立复验

在 D 成果检出根目录运行。B_ROOT、C_ROOT、E_ROOT、F_ROOT 指各表中 SHA 的私有只读源码目录（含各自命名空间）。B_ROOT 使用正式同步版本 042d501；三个公共记录完整复建约需数十秒。构建和回放选择新输出目录；同版本样例可直接读取已提交的 common-full。F 的 decoder 和 plyfile 依赖安装命令见其固定提交的 reports/DIY-F/RESULT.md。

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=
work=$(mktemp -d)
export PYTHONPATH="$B_ROOT:$C_ROOT:$E_ROOT"
for variant in short full skew33; do
  python -m cfsd.sensors.capture_sequence --variant "$variant" --seed 42002 \
    --output "$work/$variant" --truth "$work/$variant-eval"
  (cd "$work/$variant" && sha256sum -c SHA256SUMS --status && sha256sum SHA256SUMS)
  mode=multi-required
  if [ "$variant" = skew33 ]; then mode=diagnostic; fi
  python -m cfsd.sensors build-recording --mode "$mode" --manifest "$work/$variant/capture.json" \
    --calibration "$work/$variant/calibration.json" --output "$work/$variant-rig"
done
python -m cfsd.geometry.tests.record_cost "$work" "$work/products"
python -m cfsd.geometry.tests.round2_common "$work" "$work/products" "$work/checks.json"
python -m cfsd.geometry.fixture "$work/yard" --truth "$work/yard-eval"
python -m cfsd.geometry.compare_visibility reports/DIY-D/build "$work/yard-eval" "$work/ab.json"
python -m unittest discover -s cfsd/geometry/tests -v
pack=reports/DIY-D/round2/common-full
python -m cfsd.enhance.d_export "$pack/build" "$work/c-output" --mode mock
python -m cfsd.enhance.e_library "$pack" "$work/c-output" "$work/e-library" --view side
python "$F_ROOT/cfsd/neural-graphics/round2/verify_scene.py" "$pack/build" "$pack/web" "$F_DECODER" "$work/f.json"
python -m cfsd.geometry replay "$pack/web" --at-ns 1800000011507000123
git log --reverse --format='%H %s' f7abdef..HEAD
git diff --name-status f7abdef..HEAD
```
