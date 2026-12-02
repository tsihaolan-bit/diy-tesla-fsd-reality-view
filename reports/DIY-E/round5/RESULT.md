# DIY-P0-E-005 · 显示追平、切视角与生成图层对照

Agent E · v5.1 · 任务提交 `b0d58f572fd14a33d901437fa571cc12cb7cf84f` · 开发基线 `b19029725b3a0c3c709e3e1d78a78445ecbbf616` · 成果分支 `exec/diy-e-viewer`。首次纯 DIY 入口 `e311c46a6f046712be8c022b0aa36ee30c526c41`，连续实录和旁路交接 `be6949d7fda82ce8318fed614706c7bbbc5c51af`，最终代码 `bcb9ee76cd6bbab8a74e300bc351db4fe24a64c8`。报告提交可用 `git log -1 --format=%H -- reports/DIY-E/round5/RESULT.md` 查询。[复跑交接](HANDOFF.md) · [模型旁路接口](MODEL_INTERFACE.md)

## 验收

| 项目 | 结果 | 实测 |
| --- | --- | --- |
| 连续真实观测纯 DIY | PASS | AZIMUT-3 室内移动机器人，真实 RGB-D 首尾间隔 29.986566607 秒。198 帧进入 D，49 帧隔离留出。E 接入 6 个截止和 198 个原片 ID。CPU 浏览器抽验首、中、末的 `az3-0000`、`az3-0162`、`az3-0246`，原片解码与相应几何像素同时通过。 |
| 真实同相机重投影 | PASS | 使用原生 640×480 K、D 相机位姿和已发表的原片关联，6 处比对 B 与 D 原片 RGB 像素一致，生成界外未知掩码。首、中、末投影支持分别为 4,415、7,688、2,793 像素。此项是同观测描述性对照，未作留出画质结论。 |
| 0/2,000 ms 固定链路 | PASS | 同一合成 30 秒、300 批、593 个曝光、源时钟 1×，分别记录 send、receive、D 写完、HTTP、解码和实际像素。无附加丢包、限速或抖动。两次末段均绘出 `front-0299` 对应的 D 末块，并完成切视角。 |
| 默认与优化的末块冷启动 | PASS，2/3 对 | 同一次录制的同一末块、相机、画布与门槛。两对成功样本分别 18.441→12.603 秒、16.211→11.851 秒。快速档有一次未获规定的正像素证据，单列。 |
| 缓存、历史与弱网 | PASS／有限 | 固定延迟的交互轮次在接收后续数据时保留已收历史的原片 ID 和截止，随后自动追至末块，renderer 缓存峰值为 2。另用 Chromium 断线／恢复，暂停时保持 `front-0000`，显式恢复实时后追至 `front-0299`。某些冷运行切视角或追平超时，单列失败。[断线事件](evidence/reconnect.json) |
| StreetNVS / AnyView-DVS 输出对照 | PASS，协议模拟 | 同一 D 快照、侧投影、独立参考、源相机/曝光、目标相机/帧和有效掩码。两个模拟选项都实际解码 4 张图片。超时取消、晚回包、过期和关闭都回退至交互 DIY。测试中 3D 基础层及原片状态保持可用。 |
| 连续真实道路、两模型推理 | 未测 | KITTI 是单帧回归。AZIMUT-3 是真实室内移动机器人。StreetNVS / AnyView-DVS 的官方 CPU 读取与相机接口已有 C/D 证据；没有推理权重输出、画质或 GPU 计时。 |

AZIMUT-3 的数据来自 IntRoLab 官方 RTAB-Map ROS 示例，使用已登记的 OpenNI RGB-D 和 CameraInfo。深度为实测配准的光轴 Z，轮式里程计与头部 TF 链给出相机位姿，实际时刻来自原 ROS header。样例的 2D 激光话题不进本轮重建。原包无单独媒体再分发许可，原片、派生图片和可视缓存留在私有目录，版本控制保存复跑代码和哈希。RTAB-Map ROS 代码 BSD-3-Clause；DIY 代码 Apache-2.0，前端 Spark/Three.js 为 MIT。[官方样例](https://github.com/introlab/rtabmap_ros/releases/tag/0.23.13) · [输入诊断](evidence/robot-source.json) · [真实浏览器事件](evidence/robot-viewer.json) · [相机与输入哈希](ROBOT_PAIRS.json)

合成路线的可重复定位点：

| 内容 | 选择位置 |
| --- | --- |
| 跟随 | 首批 `1799999999007000123` ns，`front-0000`；实时首绘事件记录变化像素。 |
| 侧视 | 暂停于同一首批后按侧视；已收 `front-0000` 和几何截止保持一致，以 `view_switch_drawn` 定位。 |
| 转弯 | 槽 125，`1800000011507000123` ns。原片可选 `left-0125`；侧视对照用独立目标 `heldout-side-0125`。 |
| 再次显露 | 槽 200，`1800000019007000123` ns。C 的 0.12 m 侧视评测标出 12 个再次显露像素，打开该槽固定侧投影与参考图。 |

## 软件渲染与高延迟

Chromium 156、ANGLE SwiftShader、800×560 视口、DPR .55；两档使用 198×123 的绘制缓冲、同一 SPZ 和同一像素门槛。有几何与无 Spark 的 RGB 实读至少一个通道相差大于 1 才计有效像素。两档的末次跟随均为 13,196 个变化像素，渲染身份和帧序号一致。

| 交互运行 | 额外延迟设定 | 发送→接收 P50 / P95 | 末批接收→D 写完 | D 写完→最终绘制 | 末批接收→最终绘制 | 末批发送→最终绘制 | 历史按键→像素 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `paired-quiet` | 0 ms | 0.180 / 4.693 ms | 1.156 s | 9.492 s | 10.648 s | 10.649 s | 6.439 s |
| `paired-high` | 2,000 ms | 2,003.805 / 2,066.405 ms | 24.979 s | 32.168 s | 57.147 s | 59.174 s | 2.339 s |

每档 300 次发送与接收配对，实际发送跨度分别为 29,901.020 ms 和 29,900.120 ms。可见的新几何每档取 3 个，未显示的中间快照保留在历史索引。以 Linux `CLOCK_MONOTONIC` 关联 Python 发送／接收／D 提交与 Node 观测。用页面 `performance.now()` 的调用往返中点标定浏览器偏移，本轮开头半往返界为 1.422 / 2.447 ms。原始曝光保留独立的录制时钟；界面年龄用最近已接收源截止减原片曝光／几何截止，未收到的源端实况仅写测试旁路。

两轮末块写完到 HTTP JSON 解析分别为 2.605 / 9.442 s，HTTP 到 renderer 启动 0.020 / 0.058 s，renderer 启动到静态初始化 0.719 / 1.772 s，静态请求与初始化 0.089 / 0.186 s，静态初始化结束到帧准备 0.072 / 8.083 s，帧准备到有效像素 5.987 / 12.627 s。高延迟轮末批在 D 等待 23.574 s，整条差值包含同机 CPU 排队、浏览器调度与读回。只有发送至接收可直接归因于本轮延迟发生器；该轮端到端差值不用于估算每增加 2 秒的预期总效果。观看端可操作已收历史，不额外等待模拟链路。

D RSS 峰值为 46,400 / 47,188 KiB。机器人限于 0.075 m 体素、每批 12,000 采样和 35,000 体素点，D 峰值 51,584 KiB，报告舍弃 43,575,447 样本、淘汰 140,205 体素，保留未知区域。E 机器人静态服务峰值 21,732 KiB；不包含 Chromium 渲染进程。[0 ms 事件](evidence/paired-quiet.json) · [2,000 ms 事件](evidence/paired-high.json) · [机器人 D 资源](evidence/robot-d-metrics.jsonl)

### 默认档瓶颈与优化

第四轮 MAINLINE 的 0.46 秒与 7.32 秒提供了排查基准，本轮默认实时路径出现过末块跟随或切视角超时，不能把它们当成同一轮次的完整配对。为拆出显示成本，在同一份第四轮 D 归档对同一末块冷开三对；控制档和快速档交错执行，同一 198×123 缓冲都要求 13,196 个可复核变化像素。两对通过时，静态初始化结束到帧准备分别由 527.3 降至 34.6 ms、211.8 降至 27.7 ms。优化跳过声明 `obj_cap=0` 的空动态 SPZ 解码，在首块有效显示前延后占位动画，并取消已经被新几何代替的中间准备。历史点仍保留，当前相机和已经解码的同一原片可复用。仅在 `?quiet=1` 启用这组改动。第三对默认档 11.447 秒通过，快速档未过 45 秒的浏览器检查。结果支持减少空动态解码，不足以承诺任意高负载下的追平时间。[配对原始结果](evidence/cold-pairs.json)

## 跨组与复跑

| 内容 | 固定提交／哈希 |
| --- | --- |
| 机器人归一化 | B `fc6f12640153fb78994b221aff4d00dba42a335d`，官方 ZIP `efed08b29c3196e095f5e54d1bb0020c25b7126b2cf5b6c52f4db79d9ac53b8b`，观测索引 `5367977d486ac351f7e0aa64d6baf882482dd498ec98e7114735fb98ba3bee58`。 |
| 机器人 D / E | D `f231fb4182815c5bf82f84d8bf52e11e599b11ab`，D Web 索引 `6cfe961e9f71b9b421ff460e8e9f8404ef4a3bcc2829155042d8e17503657bc7`，末块 SPZ `419dbad0ae8877d22699fc308e19a7f74ce96c526d4297c8c53812e11651ff39`。同相机对照清单 `ebd6d26ff7a7efbca468c1d79fe11cfcbd514b8c34b2b34b714e2eee228d2269`。 |
| 30 秒合成 | B `042d50156d5b685d25966286765bb8a2873ae8ba`，父输入清单 `1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad`；D `685d9c4a5a62f5afe32a7f6100243125cf38eb51` 的增量引擎。 |
| C 对比与模型 CPU | 对照素材取 C `1fe2ffc2ee6472f1af07198dfe78fbbaf176c6f9` 的槽 125、200 固定侧视；E 浏览器实际激活槽 125、随后跨截止清空。C `06d3603b913e3945e58b4c173f49eea7cd27f676` 对同批机器人实录交付官方读回；E 复用报告和绑定清单。 |
| A 参照及本地依赖 | A 第五轮原版 DIY 观感参照 `cdb32203cdab54c393d72cce21461524f924fe1b`，其 60 帧素材标注独立合成。E 测试使用已锁定的 A 离线 Three.js/Spark 包。 |

开跑前按 [真实入口](HANDOFF.md) 复用 B Rig 与 D 私有缓存。更改 viewing 模式不会改变输入或 D 写入。下面用第四轮可复用 D 固定检出生产配对输入，运行目录每档必须是新的。

```bash
export V=/workspace/scratch/diy-e-r5
export R=/workspace/scratch/diy-e-r2
export D=/workspace/scratch/diy-e-r4/D-next
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=
(cd "$D" && python3 -B -m cfsd.geometry.packets "$R/full-admitted" "$V/packets-64" --cameras front left)
export PYTHONPATH="$D:$PWD"
export DIY_R5_PACKETS="$V/packets-64" DIY_R5_A_PACKAGE="$R/a-demo" DIY_R5_FINAL=1800000028907000123
DIY_R5_QUIET=1 DIY_R5_DELAY=0 DIY_R5_OUT="$V/replay-0" node cfsd/viewer/tests/round5.cjs
DIY_R5_QUIET=1 DIY_R5_DELAY=2000 DIY_R5_OUT="$V/replay-2000" node cfsd/viewer/tests/round5.cjs
```

Node 负责开启 Viewer、将输入以源时间 1× 发送、从软件浏览器验证像素、记录测量。当前脚本先保存首末块阶段记录，再检查历史切视角，便于分开计算追平和操作耗时。上表的交互轮在流传输期间暂停、切侧视和恢复。只需阶段性能时可设 `DIY_R5_MEASURE_ONLY=1`。固定录制输入放在生产端，Viewer 只读取 D 已提交的目录。另用静态入口对机器人采样首、中、末，图像不上传。

```bash
python3 -B -m cfsd.viewer.serve --offline --port 18854 --a-package "$R/a-demo" \
  --d-export "$V/robot-d" --b-capture "$V/robot/rig"
# 另开终端
DIY_R5_URL=http://127.0.0.1:18854 DIY_R5_SNAPSHOT_SET=first,middle,last \
  DIY_R5_SNAPSHOT_MODES=1 DIY_R5_DPR=.35 DIY_R5_OUT="$V/robot-visible.json" \
  node cfsd/viewer/tests/round5_snapshot.cjs
```

末块冷启动配对使用第四轮 D 的 `d-dual`，从 E 根目录执行。

```bash
python3 -B -m cfsd.viewer.serve --offline --port 18855 --a-package "$R/a-demo" \
  --d-export /workspace/scratch/diy-e-r4/d-dual --b-capture "$R/full-admitted"
# 另开终端
DIY_R5_URL=http://127.0.0.1:18855 DIY_R5_SNAPSHOT_MODES=0,1,0,1,0,1 \
  DIY_R5_OUT="$V/cold-pairs.json" node cfsd/viewer/tests/round5_snapshot.cjs
```

[源和产物校验和](evidence/input-output.sha256) · [生成旁路响应](evidence/generated-contract.json)

## 失败与个人机项目

- 默认档 `DIY_R5_QUIET=0 DIY_R5_DELAY=0 node cfsd/viewer/tests/round5.cjs` 有冷轮次未在 75 秒内获得所需的新视角或末块跟随像素，原始错误 `page.waitForFunction: Timeout 75000ms exceeded.`。保留失败轮次，不能用未绘制记录作成功延迟。[切视角超时](evidence/baseline-switch-timeout.json) · [跟随超时](evidence/baseline-follow-timeout.json)
- 第三组快速档归档复跑返回 `page.waitForFunction: Timeout 45000ms exceeded.`。独立无操作实时轮高延迟档的末批发送到绘制达到 102.186 秒，其中帧准备至像素 53.475 秒。保留它作为软件渲染高方差样本。[独立高延迟样本](evidence/measure-high.json)
- 机器人早期开全库验收在软件栅格检查中长时间无推进，主动结束该全量浏览器用例。最终验收采用同一真实缓存的首、中、末独立浏览器读回及六块同相机检查。198 个原片是目录数，未将其计为全量浏览器解码。
- 生成旁路最初在持续重建时测试超时，单独重跑后两种选项、关闭及过期成功。篡改生成资产哈希会拒绝旁路，9 个基础快照仍可加载。模型输入只做登记、CPU 读取和接口模拟；D 条件掩码以 C 纠正后报告为准。[损坏清单回退](evidence/corrupt-sidecar.json)
- 个人机后续用同一 B 实录的纯 DIY 基线，分别验证持证 StreetNVS 与 AnyView-DVS 权重和 GPU；锁定共同目标时刻、像素网格、掩码与源相机集合后再量质量、耗时和峰值显存。本地 Isaac、Vulkan/DLSS 和有标定的连续真实道路分别验收。
- Python 18 项、Node 状态机 9 项通过。冻结清单 251 文件、零异常。提交范围只含 `cfsd/viewer/` 与 `reports/DIY-E/round5/`。[回归日志](evidence/regression.log) · [文件清单](FILES.txt) · [证据校验和](evidence/SHA256SUMS)
