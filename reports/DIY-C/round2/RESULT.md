# DIY-P0-C-002 · D → C → E 第二轮结果

C 已把 D 发布的 30 秒共同记录接入可选增强路径，覆盖 D 保留的全部 6 个快照、18 个固定视图。B 的验证器接受了整段关闭、CPU mock 和超时回退的全部 54 份结果；E 的实际浏览器在缺前视快照显示了 C 的鸟瞰修复图，已知点的坐标、像素值和整图字节均对齐。真实模型、笔记本显存、真实链路时延和实拍画质尚未测量。

## 可复跑的交付

[整段 C 索引](common-full/index.json) · [加载命令](HANDOFF.md) · [E 浏览器核验 JSON](common-browser/browser.json) · [E 实际截图](common-browser/e-browser.png)

| 端点 | 实际使用的提交 | 产物 |
|---|---|---|
| MAINLINE taskC | 31959d74bad753b62ec31bee2f2dd6250877bbff | DIY-P0-C-002 v2.0 |
| C 开发基线 | 8c0647298e7034b1c19bebc752c3a9063580cfed | 上轮成果分支，继续追加；首轮报告保留 |
| B | 23bee7a80ff6e35a035eb8e0d43dc34d2b79660e | 正式 full 记录生成器、Rig 构建、validate_c_view |
| D | f7abdefdb0f62c83252b9c1f98ac3263e2da1582 | 上轮真实发布，两快照、三视角 |
| D | fe009b733f6b567a82f1f79cf323beb5af76039b | 本轮先行四时刻侧视包，沿用 B 首轮数据 |
| D | 6b7d954234abb9f7271a5cf849aeb941e4451775 | 第二轮共同短片实物和独立复建使用的代码 |
| D | 82a03ae22b8dcaff94b27e5fd80be695339f0a5c | 本轮 common-full/build 和 web，整段验收的直接输入 |
| C 交接 | ebbc4defe79bed2a907713ff65fbe023229bb8af、bb8d90478f61023805628eca4c91aa61f775e9e6 | 先发三视角样例；第二个提交校正 B 验证器命令 |
| C 正式数据包 | c8ab0e80bced526fe03b026e58121e270cfdad6e | 推送 common-full/index.json 和 18 个可独立打开的视图 |
| E | e3e72fd1588686847143d99f2f678becc3eddbb4、1002e349ba8542d72f91c9d871a3137b6720bd84 | 分别运行首包和正式整段的真实观察台；C 在私有 CPU 检出执行 |
| C 验收代码 | 7c6ccda1b5e048c63e81036822c2454a5fa0f704、8711253976175e5dcb2dfa80466a740bce623725 | 增加整链核验、单卡预检、门控测试与时钟检查 |
| C 最终报告 | 分支 exec/diy-c-enhance；报告提交 SHA 可用下方 git log 读取 | 等待 MAINLINE 审核 |

## 验收账

| 验收 | 结论 | 实测证据 |
|---|---|---|
| 先跑 D 旧发布物，再跑本轮短片和共同整段 | PASS | [旧 D 三路](audit-d1.json) 6×3、[短片三路](audit-short.json) 15×3、[整段三路](audit-full.json) 18×3 |
| 原图、深度、支持、动态、确认掩码逐帧哈希一致 | PASS | 每个输出与对应 D 文件逐字节哈希对照；整段每种模式的 18 行都保留各文件 SHA |
| 双相机源帧、单位、姿态、像素中心、确认/动态区 | PASS | 对 B 的 593 帧核对 ID、相机和精确时刻；重建 D 输入文件的 121 项哈希全部一致；有可用原片的 11 个条目另与 B 解码像素对齐。[同源验证](recording.json) |
| 快速切视角、同场景新快照、断连、延迟返回与重新选择 | PASS | 15 项测试通过，含正式整段 geometry.json 的并发顺序回放；在途旧结果和旧绘制回调均被丢弃，同视图重复请求复用 ticket。[测试输出](tests.txt) |
| B 掩码极性和像素来源 | PASS | B 验证器逐条核对全部 117 份三路输出；C 独立断言差异像素数恰为 repair + completion。几何确认掩码随原快照独立保留 |
| D→C→E 同一已知点、E 打开实际 C 包 | PASS | B 源点在 D 截止时已采集；E 整图 RGBA 哈希与 C 该类修复图一致。[共同记录浏览器证据](common-browser/browser.json) · [首包浏览器证据](browser/browser.json) |
| 本地单卡 runner 预检 | PASS | laptop_v2 默认仅检查本地资源、输出位置、磁盘余量。检查缺权重返回 2 并写明降级档位，测试不会反序列化权重。真实执行需显式 --execute，沿用上轮 GPU 峰值、失败阶段和原图回退记录 |
| 真实 Difix/NF 画质、笔记本峰值与吞吐、现场网络 | 未测 | 无 GPU、实车、实验室服务器或实际弱网负载；实际显存与真实画质保留 null |
| 原仓保护 | PASS | 冻结检查 251 个文件、0 个问题。首轮 RESULT.md 与基线一致；逐提交和累计 diff 范围见下。[哈希检查](base.txt) |

## 同一记录与画面

B 的 `diy-b-turn-occlusion` full v2.0，种子 42002，30 秒、名义每相机 10 Hz，64×40。B 的 SHA256SUMS 文件值为 `1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad`，重生后已校验其所列文件。D 的轨迹包含 300 个采样槽，前相机 293 帧、左相机 300 帧，左相机偏移 7 ms，前相机在 125–131 槽缺帧。D 的 20 ms 原版同步器配出 293 组，余 7 个左机位单帧。正式缓存按每 100 槽、机位集合变化及末槽保留 0、100、125、132、200、299；C 消费这六个截止的 follow、side、bev，没有补造缺失的前相机图像。输入与轨迹的完整采样参数在 recording.json。

独立重建用同一 B 记录、0.12 m 体素和 D 的 conservative 配置。D 发布物中 C 消费的索引、source、时间线和图层组成归一化文件清单，哈希为 `5a0cdc497e6a469f40f8ee0ef53fb97330d2fd8d994ae078568dbe16d7f9fb60`。C 实际发布的 common-full/index.json 文件哈希为 `1e6043f05f91f793e1a0f3cad74953378b4c24e86cedd888c89dc86eb8684dfd`。重跑会产生新的完成时钟和计时，逐图层哈希及像素才用于判定重现。

转换公式为 `T_cw = inverse(T_world_camera)`，以及 `K_C = [[1,0,-0.5],[0,1,-0.5],[0,0,1]] × K_D`。输入轴向深度以米计，零表示未知。校验分辨率、正深度和支持区一致、确认区属于支持区、源帧不重复、每资源不超过截止，并核对原版相对秒对应本次实际曝光。E 按相机投影使用固定栅格尺寸和同一快照的 D web bundle。

B 的已知点来自 left-0118 的像素 (32,30)，源相机光轴深度为 5.553 m。变换至 D 局部 FLU 后，在缺前视的 s00125 鸟瞰图上轴向深度为 11.99992847442627 m。D 半像素中心投影 (17.789985, 30.056826)；C 与 E 的整数中心投影 (17.289985, 29.556826)；实际采样像素 (17,30)，E 解码 RGB 为 [104,112,123]。整张 64×40 的 RGBA SHA-256 为 `c0a1dbce4b20693b164d276e39c5f9ae553beb9d87698a1439d10c6af882e54e`。该核验针对 E 显示的 C 固定图层，交互三维相机是另一条显示路径。

![E 离线观察台显示缺前视快照的 C 鸟瞰修复图](common-browser/e-browser.png)

## 处理方式和区域统计

每个结果都有几何、增强、逐通道绝对差、修复/补全掩码、当时的几何确认掩码及两套时钟。几何支持白色为有观测；修复/补全白色分别表示在支持内/支持外的像素实际发生变化。E 加载器按类别展示增强，同时保留 D 的独立几何和原片；C 包索引可直接打开 difference.png。其他增强器关闭。

D1 有完整动态标注时允许邻域 mock。第二轮的输入缺少逐像素运动标签，D 明确给出运动未定掩码。此时仅对当前确认、有支持、未标为动态的像素做轻微逐像素色调变换；禁止从邻域填洞或从旧视角复制。连未定掩码也缺失时返回原图。整段 18 个视图中 17 个实际发生修复，另外 1 个没有可应用的改动，正常返回几何。

| mock 实测区域 | 几何样本像素 | 修复像素 | 补全像素 |
|---|---:|---:|---:|
| D1 深度/运动边缘 | 12787 | 1562 | 4590 |
| D1 有支持、非边缘静态区 | 3930 | 2021 | 0 |
| D1 未知区 | 24706 | 0 | 4590 |
| full 深度/运动边缘 | 14238 | 2045 | 0 |
| full 可确认静态且非边缘 | 0 | 0 | 0 |
| full 未知区 | 30522 | 0 | 0 |
| full 有支持、运动未定 | 15558 | 4024 | 0 |

边缘使用四邻域运动掩码变化或轴向深度跃变，是遮挡边缘的几何代理，各行可重叠。运动未定没有被计作静态。full 总计修复 4024 像素、补全 0 像素；没有独立实拍目标用于宣称真实画质改善。

## 等待、显示与资源

单用户选择由 Demand 持有 scene/snapshot/clock 和 projection 的选择代号。切换或断连立即作废旧代号；显示回调绘制前再次 accept，过时则跳过绘制。后台限制一项在途和一项等待。same-snapshot 的后续同视角请求可复用关键帧；D 此次每个快照/视角仅给出一张，所以整段实际不跨选择重投影。非零重投影路径另用可控运动测试覆盖。超时对照采用事件门人为推迟真正启动的后台作业，5 ms 截止返回原图；18 个旧结果全部失效。

CPU 为 Intel Xeon Platinum 8573C，nproc=5，单工作线程，BLAS/OMP 各 1。Python 3.12.14、NumPy 2.3.5、Pillow 13.0.0。下表为本次 full 的 18 个 64×40 请求，首个值来自本次新 worker；中位数含首个样本，OS 页缓存未清空。CPU mock 不加载权重。

| 操作 | 首次 ms | 中位 ms |
|---|---:|---:|
| mock 等待 | 0.060668 | 0.074078 |
| mock 计算 | 0.179675 | 0.077578 |
| 展示决策 | 0.112623 | 0.105486 |
| 跨帧重投影 | 0 | 0 |
| timeout 的真实截止等待 | 5.134068 | 5.097086 |

独立从 B 的完整 Rig 建上述六个 D 快照，本机计时 13.441 秒；C 黑盒回放加 I/O 的耗时独立列在 audit-full.json 各模式的 package_and_io_seconds。E 使用系统 Chromium 156.0.8078.79、Playwright 1.62.0、SwiftShader 软件渲染，Three 0.180.0、Spark 2.4.0 安装在 /tmp/r2c/js。一次新浏览器上下文从导航到选定快照为 13064.26 ms，切至 AI 层并完成图片解码为 6005.93 ms；其中该 PNG 本地 HTTP 资源条目为 55.80 ms。这些包含 UI 等待与软件渲染，不能用于推断 GPU 推理或现场网络延迟。

## 复现

从 C 分支根目录运行，B_ROOT 指向上表 B 的固定检出，D_CODE 指向 6b7d954，D_FULL 指向 82a03ae 的 reports/DIY-D/round2/common-full，E_ROOT 指向 1002e34。选择新目录；不需合并相邻分支。

```bash
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=
r=reports/DIY-C/round2
w=$(mktemp -d)
PYTHONPATH="$B_ROOT" python -m cfsd.sensors.capture_sequence --variant full --seed 42002 --output "$w/full"
(cd "$w/full" && sha256sum -c SHA256SUMS --status && sha256sum SHA256SUMS)
PYTHONPATH="$B_ROOT" python -m cfsd.sensors build --manifest "$w/full/capture.json" --calibration "$w/full/calibration.json" --output "$w/rig"
PYTHONPATH="$D_CODE" python -m cfsd.geometry build "$w/rig/observations.json" "$w/build" --front-camera front --require-sync --key-every 100 --voxel .12 --conservative
python -m cfsd.enhance.recording_check "$w/full" "$D_FULL/build" "$w/build" "$r/common-full" "$w/recording.json"
PYTHONPATH="$B_ROOT" python -m cfsd.enhance.audit_exchange "$D_FULL/build" "$w/audit-full.json" --published "$r/common-full"
python -m unittest discover -s cfsd/enhance/tests -v
PYTHONPATH="$E_ROOT" python -m cfsd.enhance.e_library "$D_FULL" "$r/common-full" "$w/e" --view bev
PYTHONPATH="$E_ROOT" python -m cfsd.viewer.serve --offline --library "$w/e/library.json" --deps "$E_NODE_MODULES" --port 28776
# 在另一终端，使用同一 w、D_FULL、r
python -m cfsd.enhance.browser_check http://127.0.0.1:28776 "$D_FULL/build/s00125/source.json" "$r/common-full/s00002/bev/view.json" "$w/browser" --known-point "$w/full/known_point.json"
# 仅本地资源预检；默认不导入 torch，也不查询设备
python -m cfsd.enhance.laptop_v2 "$SEQUENCE" "$NEW_RUN" --mode nf --weights "$LOCAL_NF"
```

基线以上逐提交可用 `git log --reverse --format='%H %P %s' 8c0647298e7034b1c19bebc752c3a9063580cfed..HEAD` 检查，最终报告 SHA 用 `git log -1 --format=%H -- reports/DIY-C/round2/RESULT.md` 读取。新代码、样例与证据仅落在两处授权目录；[全量路径清单](FILES.txt)。v1.0 入口与历史报告可继续使用。完整记录中的合成图像与轨迹来自任务授权的 B/D 程序；DIY 源码沿用根 Apache-2.0 和 NOTICE。依赖使用 NumPy（BSD-3-Clause）、Pillow（HPND）、Playwright（Apache-2.0）、Three.js 和 Spark（MIT）；没有新增模型权重、AV2 或未核实授权的车辆资产。真实 NF/Difix 仍受上轮记录的模型研究/评估条款约束。

## 异常与边界

首批交接命令漏了 B CLI 的 --view。原命令 `python -m cfsd.sensors validate-c-view reports/DIY-C/round2/handoff/s00000/follow/view.json` 返回 `__main__.py validate-c-view: error: the following arguments are required: --view`，已在 bb8d904 修正并复验。首次用 `/usr/bin/time -f ...` 计时时返回 `/bin/bash: line 4: /usr/bin/time: No such file or directory`；改用 shell 的 time 后独立建图成功。D 首版尚无整段同步准入时启动过探索性构建，D 发布支持同步的版本后停止了该私有作业，正式证据取自其发布缓存及上述可复现命令。本轮 CPU 验收无失败项；信息不足处保守回退，未把替身、时间门控或程序生成的输入计作真实模型或实车测试。
