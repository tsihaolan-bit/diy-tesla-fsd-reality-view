# DIY-P0-E-006 · 实时末帧与历史切换

Agent E · v6.2 · 任务提交 `019cadee517ffd9a4580f760ba57367f78e1ed7e` · 开发基线 `5a56f957273922d3e5ea8e4bce3e8a9b521df60e` · 成果分支 `exec/diy-e-viewer`。首份下游交接 `bcb89c596ef1cf9fbdae0219d796af94db71f8e4`。[任务单](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/019cadee517ffd9a4580f760ba57367f78e1ed7e/tasks/TASK.md) · [首份复跑入口](HANDOFF.md)

## 实际跑通

| 验收 | 结果 |
| --- | --- |
| 约 30 秒真实机器人自动显示末块 | 新版 E 独立三轮均在开页后 55 秒内画出 `az3-0246`。每轮 198 建图批，49 帧留出隔离，源观测跨度 29.986566607 秒。末批 197，截止 `1368730093379422240` ns，198×123 缓冲中均为 19,698 个变化像素。 |
| 历史与实时 | 两档均在实时显示末块后切侧视，历史回到 `az3-0000` 并保持原片和几何 ID，恢复后再次画出 `az3-0246`。额外一轮在生产继续推进时暂停，D 已收序号由 38 至 43，屏幕所选 `az3-0047`、首块截止和视角保持。 |
| 新增真实采集 | KITTI Raw `0009` 真实道路 5.155 秒，41 张原片、6 个截止。IntRoLab `stereo_outdoorA` 室外移动机器人 14.873 秒，96 张原片、13 个截止。均通过首、中、末像素、侧视、全原片解码、留出隔离和断线恢复。 [场景、哈希和命令](ROAD.md) |
| 原版轻量和全量历史跳转 | 分别用 55,000 和 128,558 点，按槽 0→11→6→0 验证可解码原片与不同的画布哈希。原片最长等待 7.417 / 12.834 秒。 [A 原版证据](evidence/upstream-history.json) |
| 30 秒合成回归 | 0 ms 档发出 300 批、593 个曝光。软件浏览器自动画出 `front-0299` 与同批末块，13,196 个变化像素。 [合成回归](evidence/synth-current-0.json) |

像素证据以同一视角中启用和关闭 Spark 的真实 framebuffer 差异为准。Viewer 将两次读回排到 WebGL2 像素缓冲，用 fence 异步等待，选择被更新或取消时丢弃旧证明。资产临时不可用时保留上一组确认绑定；下次轮询仍可追到目标。历史游标按观测截止找位置，轮询加入的新媒体不会把正在准备的历史选择换回旧位置。原片解码、HTTP、静态文件解码、帧准备和像素完成记录各自时间。浏览器据实际帧号和 Renderer 快照 ID 校验后才标记像素成功。

## 末块阶段计时

同一 B 数据、D 参数、A 依赖、Chromium 软件渲染、画布和像素门槛。旧版是任务给定基线。页面 `performance.now()` 与发送器、D 的 Linux 单调时钟分别校准。环境生成墙钟为首批发送至 D 末次提交；开页到绘制从浏览器导航计时，55 秒的比较使用此列。下表为五次独立 E 运行。

| 运行 | 单向配置 | 末批在 D 排队 | 末批接收→D 写完 | D 写完→JSON 解析 | 静态请求解码 | 帧准备→像素 | 环境生成 | 开页→末块像素 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 旧版 | 0 ms | 6.598 s | 7.893 s | 2.553 s | 45 ms | 9.016 s | 37.881 s | 50.844 s |
| 旧版 | 2,000 ms | 14.646 s | 16.452 s | 1.196 s | 111 ms | 5.877 s | 48.439 s | 60.132 s |
| 新版 | 0 ms | 7.570 s | 8.560 s | 0.856 s | 204 ms | 7.757 s | 38.550 s | 51.700 s |
| 新版 | 2,000 ms | 2.746 s | 4.139 s | 0.464 s | 60 ms | 5.027 s | 36.142 s | 46.517 s |
| 新版，流中暂停 | 0 ms | 见事件 | 见事件 | 见事件 | 见事件 | 见事件 | 39.012 s | 49.770 s |

旧版 2,000 ms 档于 55 秒窗口失败，实为 60.132 秒完成同批绘制。该次 D 已在开页后约 50.244 秒写出末块，JSON 已在 51.440 秒解析；剩余约 8.692 秒含等旧 renderer、解码、准备和实际绘制。新版的 2,000 ms 档，末批发送到像素为 15.462 秒，较旧版 28.340 秒短。同期 D 排队从 14.646 降到 2.746 秒，整体差异有同机负载成分。0 ms 档开页总时间较旧版增加 0.856 秒，帧准备到证明降低 1.260 秒。每个基线档各一次，新版 3/3 为 E 观测，尚无 A 组织的三次正式汇总。B 用 E 首份交接另跑了真实流，旧 quiet 路径曾在已接收末块并提交选择后发出 `geometry_unproven`，最终等待 95 秒超时。[B 独立复跑](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/38f209164a8915bd48eae9975c00770b5e985218/reports/DIY-B/round6/RESULT.md)

新版 0 / 2,000 ms 的发送至接收 P50 为 0.137 / 2,003.015 ms，P95 为 5.582 / 2,057.899 ms。末块异步读回为 2.438 / 1.667 秒。末块侧视均 21,124 像素，历史侧视按键到像素为 1.325 / 1.570 秒。两档结束时均保留两个 renderer，末次更新没有丢弃，且分别跳过 2 / 3 次已经过时的几何选择。[旧 0](evidence/robot-baseline-0.json) · [旧 2,000](evidence/robot-baseline-2000.json) · [新 0](evidence/robot-current-0.json) · [新 2,000](evidence/robot-current-2000.json) · [流中暂停](evidence/robot-current-hold.json)

## 固定输入和复跑

AZIMUT-3 来自 IntRoLab OpenNI RGB-D，实测配准光轴深度和原 ROS header，车轮里程计与头部 TF 提供位姿。按 B `fc6f12640153fb78994b221aff4d00dba42a335d` 的真实来源与原先归一化。官方 ZIP SHA-256 `efed08b29c3196e095f5e54d1bb0020c25b7126b2cf5b6c52f4db79d9ac53b8b`，观测索引 `5367977d486ac351f7e0aa64d6baf882482dd498ec98e7114735fb98ba3bee58`，留出索引 `9286a5952c0567ac386935cb24ef2af4909ea97d6b0c1501361230624f0c11b0`，198 批目录的排序文件校验清单 SHA-256 为 `9ae984c6040c934359ad8ad35fce9c4e2a6a8906a7f6980314fdff3de5276808`。D `f231fb4182815c5bf82f84d8bf52e11e599b11ab` 产出五次一致的 Web 索引 `6cfe961e9f71b9b421ff460e8e9f8404ef4a3bcc2829155042d8e17503657bc7` 及末块 SPZ `419dbad0ae8877d22699fc308e19a7f74ce96c526d4297c8c53812e11651ff39`。[B 数据与安装](../round5/HANDOFF.md)

将固定 D 解档到 `$D`，B 的私有 Rig 设为 `$ROBOT_RIG`。准备包时仅给每 65 个观测追加导出标记，与第五轮 D 设置相同。每档使用全新的输出目录。

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=
(cd "$D" && python3 -B -m cfsd.geometry.packets "$ROBOT_RIG" "$V/robot-packets")
python3 -B - "$V/robot-packets" <<'PY'
from pathlib import Path
import json
import sys
root = Path(sys.argv[1])
for sequence in range(0, 198, 65):
    path = root / f"{sequence:05d}" / "packet.json"
    packet = json.loads(path.read_text())
    packet["keyframe"] = True
    path.write_text(json.dumps(packet) + "\n")
PY
export PYTHONPATH="$D:$PWD"
export DIY_R5_PACKETS="$V/robot-packets" DIY_R5_A_PACKAGE="$A_PACKAGE"
export DIY_R5_FINAL=1368730093379422240 DIY_R5_VOXEL=.075 DIY_R5_SAMPLES=12000 DIY_R5_POINTS=35000
export DIY_R5_QUIET=1 DIY_R5_FINAL_TIMEOUT_MS=55000 DIY_R5_RESUME=1
DIY_R5_DELAY=0 DIY_R5_OUT="$V/robot-0" node cfsd/viewer/tests/round5.cjs
DIY_R5_DELAY=2000 DIY_R5_OUT="$V/robot-2000" node cfsd/viewer/tests/round5.cjs
DIY_R5_DELAY=0 DIY_R5_HOLD_DURING_FEED=1 DIY_R5_MEASURE_ONLY=1 \
  DIY_R5_OUT="$V/robot-hold" node cfsd/viewer/tests/round5.cjs
```

旧版在基线独立检出用同一包、参数和档位运行，加 `DIY_R5_MEASURE_ONLY=1`。原测试等 D 完成后再开始 75 秒等待，因此使用输出中末次导航计时判断绝对 55 秒门槛。末批写完、HTTP、解码和像素阶段的原始数字在对应 JSON。新版 `DIY_R5_FINAL_TIMEOUT_MS` 控制 D 完成后等待浏览器证据的超时，报告仍按绝对导航计时判断 55 秒。

合成回归复用第五轮的 64×40 双相机输入。其建图输入清单为 `1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad`。生成 `$SYNTH_PACKETS` 的命令见第五轮。 [合成包准备](../round5/RESULT.md)

```bash
DIY_R5_DELAY=0 DIY_R5_MEASURE_ONLY=1 DIY_R5_PACKETS="$SYNTH_PACKETS" \
  DIY_R5_FINAL=1800000028907000123 DIY_R5_VOXEL=.12 DIY_R5_SAMPLES=400000 \
  DIY_R5_POINTS=150000 DIY_R5_OUT="$V/synth-0" node cfsd/viewer/tests/round5.cjs
```

原版资源独立验证时，从 A 已验的离线包开启 HTTP，保持原版文件不动。A 包清单 SHA-256 为 `78511f4687dc7604162d3ba5abb82ab5ed86021d65b2931b8aa6a866da107493`。

```bash
python3 -B -m http.server --bind 127.0.0.1 --directory "$A_PACKAGE/web" 18860
# 另开终端
DIY_ORIGINAL_URL=http://127.0.0.1:18860 DIY_ORIGINAL_OUT="$V/upstream-history.json" \
  node cfsd/viewer/tests/upstream_history.cjs
```

## 待验收

真实道路 10–30 秒窗和第二条独立道路仍未取得。IntRoLab 提供了 10–30 秒的另一种室外采集。截至本报告，尚未执行个人机 Isaac、F 的 Vulkan/DLSS、模型推理和 KITTI 清晰度附加项。个人机可录制约 30 秒相机、深度、CameraInfo、车辆位姿及各自时间戳，在 0 / 2,000 ms 档验证首末批绑定和恢复追平，保存帧 ID、截止与渲染时间。

Python 单测 18 项与 Node 状态机 9 项通过。原项目冻结校验 251 项均正确。基线至成果的 Git 差异仅包含 `cfsd/viewer/` 和 `reports/DIY-E/round6/`，无删除和合并提交。首轮至第五轮报告保留。 [文件清单](FILES.txt) · [证据校验](evidence/SHA256SUMS)
