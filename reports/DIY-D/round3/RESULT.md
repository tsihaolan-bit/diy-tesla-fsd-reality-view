# DIY-P0-D-003 · 前向 RGB-D 到首块与完整场景

Agent D，任务 v3.0。任务提交 `4a0734cc5c69a6b4107438ccea22f0f4932b2e0d`，开发基线 `696c745d8536f4e2acfe5d058cdc5f60ca7f05fb`，成果分支 `exec/diy-d-geometry`。可独立检出的整段交付提交为 `23ba3a3fff52b79736f418020282629afe299cae`；本页所在提交归档报告与清单。首发提交 `ebb94d5e79329c910cc65648a30dcd8efd1c0d37`，第二轮数据的完整对照包提交 `4ad0eb2d528f57125785a9fcdfec70d8d25d2090`。

**CPU 合成实测通过。** B 第三轮目录转换器分离 left 后，D 仅用 front 的 RGB、深度、内外参和带时间戳的位姿，发布首块，再增量融合至 30 秒末尾；E 从同份 Rig 回看原片与几何，F 独立读回 SPZ/PLY。**个人 Isaac 实测待测。** 本轮没有获准的个人录包、Isaac 版本或个人本机测量，以下数字全部来自 64×40 程序合成观测。

## 给 A、E、F 的入口

| CPU 实测输入 | 可直接使用的 D 输出 | 输入身份与读回证据 |
|---|---|---|
| B 第三轮单前视 5 秒 | [solo5.zip](solo5.zip)，2 个快照、50 张原片 | [输入/输出哈希与 E 读回](solo5.json) · [全部文件](solo5.sha256) · [F 2/2](solo5-f.json) |
| B 第三轮单前视 30 秒 | [solo30.zip](solo30.zip)，7 个快照、293 张原片 | [输入/输出哈希与 E 读回](solo30.json) · [全部文件](solo30.sha256) · [F 7/7](solo30-f.json) |
| 合成 ROS 2 SQLite 协议，4 次 front 曝光，跨度 0.3 秒 | [ros-d.zip](ros-d.zip)，2 个快照 | [哈希与 E 读回](ros-d.json) · [全部文件](ros-d.sha256) · [F 2/2](ros-d-f.json) · [逐帧深度误差](protocol-depth.json) |
| 上轮相同路线，同一 D 流式接口 | [full.zip](full.zip)，D 消费 293 路次 front，E 还可从父 Rig 调用 300 张 left | [852 个文件](full-files.sha256) · [E 同步回放](e-readback.json) · [F 7/7](f-readback.json) |

从成果提交的仓库根目录执行。日常复跑只需 Python、NumPy、Pillow；首块示例自带输入。下例先建首块，再校验并选取整段末帧。

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=
r=$(realpath reports/DIY-D/round3)
work=$(mktemp -d)
python -m cfsd.geometry.stream "$r/first-input/observations.json" "$work/first" --first-only
cmp "$r/first/web/s00000/static.spz" "$work/first/web/s00000/static.spz"
unzip -q "$r/solo30.zip" -d "$work/scene"
(cd "$work/scene" && sha256sum --check --status "$r/solo30.sha256")
python -m cfsd.geometry replay "$work/scene/web" --at-ns 1800000028900000123
```

末帧为 s00292。单前视 30 秒 ZIP 的 SHA-256 为 `ca4ae150b9cb9b8e25592d22accf7fcba3c9bafac80c834941323eddd395ac6a`。E 的 --d-export 接收 scene 根目录；F 的验证程序分别接收 scene/build 和 scene/web。每个截止均有独立 SPZ、米制 PLY、投影、关联源片、世界变换和当前观测截止；两棵树的 trajectory.json 均能定位每次有效曝光的原片并核对哈希。动态分类未提供，物体层保留为空，累计点云可能有运动残影。

## 分段计时

| B 第三轮单路输入 | 有效帧 / 快照 | 首块 ms | 累计融合 ms | 快照构建 ms | 导出、读回与发布 ms | 新进程总墙钟 ms | 同时 RSS 峰值 MiB | 末帧点数 | build / web 字节 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 5 秒前缀 | 50 / 2 | 252.38 | 415.37 | 63.42 | 358.31 | 1,199.64 | 55.53 | 9,676 | 528,892 / 248,031 |
| 30 秒全段 | 293 / 7 | 286.44 | 4,721.30 | 307.64 | 1,881.45 | 7,971.21 | 62.13 | 22,085 | 4,252,049 / 1,980,100 |
| ROS 协议 0.3 秒 | 4 / 2 | 290.39 | 15.74 | 37.82 | 425.39 | 687.85 | 53.45 | 2,126 | 197,703 / 43,656 |

单路三档各实测一次。相同第二轮 Rig 的 5 秒、30 秒对照另各跑三个新进程，操作系统页缓存自然保留。5 秒首块中位 276.56 ms、总墙钟 1,454.26 ms，30 秒分别为 257.10 ms 和 8,662.55 ms。三次的 build 与 web 按文件字节一致。Intel Xeon Platinum 8573C，Python 3.12.14，NumPy 2.3.5，Pillow 13.0.0，BLAS/OMP 单线程。[5 秒样本一](cost-5.json) · [二](repeat-2-5.json) · [三](repeat-3-5.json) · [30 秒样本一](cost-30.json) · [二](repeat-2-30.json) · [三](repeat-3-30.json)

首块计时从进入 D stream 开始，包括读取 Rig 元数据、反投影、融合、打包、调用原导出器、验证 SPZ/前视图与发布索引。first_chunk_ready 写入 events.jsonl 后继续处理后续观测。elapsed_ms 用主机单调钟，ready_at_unix_ns 可供 A 对齐墙钟，observation_cutoff_ns 属于输入传感器钟。表中新进程总墙钟还包括解释器启动与退出，不含 B 转换或 E 浏览器首绘。峰值每约 10 ms 汇总同一进程组瞬时 RSS，细短峰值可能漏采，共享页可能重复计数；事件另列父进程与导出子进程各自的高水位。磁盘为实际文件长度之和。逐块记录含输入解码/反投影和三视角覆盖。[单路 5 秒](solo5-events.jsonl) · [单路 30 秒](solo30-events.jsonl) · [ROS 协议](ros-d-events.jsonl) · [上轮输入 5 秒](events-5.jsonl) · [上轮输入 30 秒](events-30.jsonl)

## 几何、因果与遮挡

- **时序及来源。** 10 Hz 路线中前向 125–131 槽缺失。50 次与 293 次有效曝光分别结束于 4.9 秒与 29.9 秒。全段保留源槽 0、49、124、136、179、182、299；136、182 是累计航向改变达到 25° 的时刻。124 和 179 两个关键帧在独立侧视评估中分别有 44、59 个像素被移动物遮挡。首块 1,690 点。B 在源世界提供程序参考位姿与传感器深度；D 使用 RDF 光轴 Z、m/mm 标注、声明的像素中心和 SE(3)，输出米制 FLU 及可逆源世界变换。用于出图的虚拟相机只提供请求位姿和 K。USD、网格、留出相机和标签均未进入建图。
- **未来突变实测。** 在同一全段的副本中替换 5 秒之后全部 243 帧的 RGB 和深度。首块与 5 秒块的 74 个文件在原全段、独立前缀及变异全段中逐字节相同，末块 SPZ 的 SHA-256 随之改变。单元测试也在进入第二帧反投影时检查首块事件、索引和原片已经可读。[哈希证据](cutoff-checks.json)
- **独立投影。** 设置单像素 (34,19)、整数中心、焦距 4、主点 (32,20)、2,000 mm 轴向深度。按手算得到局部 FLU 点 (2.55,−1,1.74) m、原世界点 (1015.05,−76,22.74) m，再投回 (34,19)，断言容差 1e−6。ROS 协议通过 TF 与仿真钟读取前向 32FC1 射线距离，B 先转为轴向 Z，再送 D。四帧和生成前原始毫米深度的有效像素集合完全相同，最大绝对差 4.51e−7 m。[单元测试](unit.log) · [协议证据](provenance.json)
- **失效诊断。** 缺深度、畸形 SE(3) 的两帧按原始 frame_id 登记，后续有效帧可正常发布。故意把射线距离标成未归一化输入时，记录 `ValueError: inconsistent depth metadata`；全段无有效帧报告 `ValueError: no publishable front RGB-D observation; see diagnostics.json`。原始缺项诊断分别为 `ValueError: missing registered depth` 与 `ValueError: expected SE(3) pose`。复跑命令为 `python -m unittest discover -s cfsd/geometry/tests -v`，12 项通过。
- **误差与覆盖配对。** 在同一目标 64×40 像素格、同一重建、同一独立 B 侧视深度上，末帧保守过滤前后覆盖从 1,313/2,560（51.29%）降至 556/2,560（21.72%）。有效配对的中位绝对误差从 0.309 m 降至 0.126 m，P95 从 6.890 m 降至 1.994 m。两次共同保留的 526 个有真值像素上深度完全相同，表观误差下降来自放弃部分像素；其余 30 个保留像素在真值上无表面。末帧跟随与鸟瞰覆盖分别为 28.55%、44.38%。独立参考仅在建图后由 B 的程序场景评估器生成。单路包的全部 PLY、SPZ、侧视深度及支持掩码与对照包逐块字节相同。[7 组配对数据](side-paired.json)

## 跨组固定版本与复建

| 交接 | 双方版本、同一输入和结果 |
|---|---|
| B → D 首发 | B 正式同步 Rig `042d50156d5b685d25966286765bb8a2873ae8ba` → D `ebb94d5e79329c910cc65648a30dcd8efd1c0d37`。第二轮 seed 42002 全段 SHA256SUMS 为 `1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad`。B `bc5b21b94b1dcf8b485353845413906d14172e02` 重新规范化后 observations/rig/depth/snapshot 四个 JSON 字节相同，D `4ad0eb2d528f57125785a9fcdfec70d8d25d2090` 的完整对照包可复验。[B 验收输出](b-compat.log) |
| B → D 第三轮 | B `35ec2f605d2ca24ec50f1bf135a9f81bd6f6386a` → D `23ba3a3fff52b79736f418020282629afe299cae`。直接消费 B 发布的 5 秒 Rig ZIP（SHA-256 `d55374b18bf87788ea693b5488361e3f1bbf2dcc57b002cd40503bbd30538d48`），同一固定转换器从相同父输入提取 30 秒 front-only Rig。各 Rig 单独封签；两份摘取的 input_sha256 与整条路线 SHA 用途不同。协议 bag 的实测输入 SHA-256 为 `cd699994150a1e3d000dad555bf407091d0260ef571fc8a69d48136647873520`。[父录制、批次、来源和窗口](provenance.json) |
| D → E | D `23ba3a3fff52b79736f418020282629afe299cae` → E `d2f7181b50caf15295b6fa02a1705890dc443746`。原样调用 E 的 Library(d_export, b_capture)，同一份 5 秒、30 秒、协议 Rig 分别读出 50/293/4 张 front 原片、50/293/4 个回放时刻和 2/7/2 个几何截止。各输入、web 索引与压缩包哈希在上表三个 JSON。上轮双相机数据另以 E `c10743b4388245658ba8ce3064288d090a29bca8` 和 `c76d57e33e624d48c411c906418f6a7aa7287a59` 复验；300 组同步时刻与 7 个更早的 D 截止合成 307 个时间点。本组实测止于 E 的离线读取接口。 |
| D → F / A | 同一 D 提交 → F `8a61201396becbf151a2fed089e5a15d12f7ec25` 的 verify_scene.py、plyfile 与 Niantic WASM 解码；三个单前视包合计 11/11 快照通过，逐个 SHA、点数、颜色及坐标误差附在上表。A 可消费上述计时 JSONL 与 ZIP；浏览器首绘和 A 的端到端计时属于下游验收。 |

下列命令在 D 根目录运行，下载的源码均使用固定 SHA，仅解至私有临时目录。B 的评测子目录与 Rig 分离。F 的解码器与 plyfile 安装到私有目录；[F 的依赖及许可](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/8a61201396becbf151a2fed089e5a15d12f7ec25/reports/DIY-F/RESULT.md)。

```bash
work=$(mktemp -d)
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=
git fetch origin exec/diy-b-sensors exec/diy-e-viewer exec/diy-f-neural-graphics
mkdir "$work/B" "$work/E" "$work/F"
git archive 35ec2f605d2ca24ec50f1bf135a9f81bd6f6386a cfsd/sensors reports/DIY-B/round3 | tar -x -C "$work/B"
git archive d2f7181b50caf15295b6fa02a1705890dc443746 cfsd/viewer | tar -x -C "$work/E"
git archive 8a61201396becbf151a2fed089e5a15d12f7ec25 cfsd/neural-graphics tools/export_web3d.py | tar -x -C "$work/F"
export PYTHONPATH="$PWD:$work/B:$work/E"
python -m cfsd.sensors.capture_sequence --variant full --seed 42002 --output "$work/r2"
(cd "$work/r2" && sha256sum -c SHA256SUMS --status && sha256sum SHA256SUMS)
unzip -q "$work/B/reports/DIY-B/round3/first-5s-rig.zip" -d "$work/prefix"
(cd "$work/prefix/rig" && sha256sum -c SHA256SUMS --status)
python -m cfsd.sensors.isaac_convert --format directory --input "$work/r2" --seconds 30 --holdout-camera left --output "$work/segment"
python -m cfsd.sensors.isaac_convert --verify "$work/segment"
python -m cfsd.geometry.tests.time_stream "$work/prefix/rig/observations.json" "$work/solo5" 5
python -m cfsd.geometry.tests.time_stream "$work/segment/rig/observations.json" "$work/solo30" 30
python -m cfsd.geometry.tests.round3_packages "$work/solo30" "$work/segment/rig" "$work/repack"
python -m venv --system-site-packages "$work/rosenv"
"$work/rosenv/bin/python" -m pip install 'rosbags==0.11.3'
"$work/rosenv/bin/python" -m cfsd.sensors.isaac_protocol --input "$work/r2" --output "$work/protocol"
"$work/rosenv/bin/python" -m cfsd.sensors.isaac_convert --format bag --input "$work/protocol" --seconds 5 --output "$work/converted"
"$work/rosenv/bin/python" -m cfsd.sensors.isaac_convert --verify "$work/converted"
python -m cfsd.geometry.tests.time_stream "$work/converted/rig/observations.json" "$work/ros-d" 5
python -m pip install --no-deps --target "$work/fdeps" plyfile==1.1.3
curl -fsSL https://raw.githubusercontent.com/nianticlabs/spz/d6c6394308a701bf04f02b756c1f964b15b9d673/spz.js -o "$work/spz.mjs"
PYTHONPATH="$PYTHONPATH:$work/fdeps" python "$work/F/cfsd/neural-graphics/round2/verify_scene.py" "$work/solo30/build" "$work/solo30/web" "$work/spz.mjs" "$work/f.json"
python -m unittest discover -s cfsd/geometry/tests -v
```

复建第二轮输入的时间与遮挡配对时，接续上一命令块，在 `$work/B` 之外另解 B 的第二轮规范化模块。round3_checks 在两次建图结束后才载入评测器。压缩包中的实测计时随运行变化，几何复现通过比较逐快照资产核对。

```bash
mkdir "$work/B2"
git archive 042d50156d5b685d25966286765bb8a2873ae8ba cfsd/sensors | tar -x -C "$work/B2"
export PYTHONPATH="$PWD:$work/B2:$work/E"
python -m cfsd.sensors build-recording --mode multi-required --manifest "$work/r2/capture.json" --calibration "$work/r2/calibration.json" --output "$work/rig2"
python -m cfsd.geometry.tests.time_stream "$work/rig2/observations.json" "$work/ref5" 5
python -m cfsd.geometry.tests.time_stream "$work/rig2/observations.json" "$work/ref30" 30
python -m cfsd.geometry.stream "$work/rig2/observations.json" "$work/unguarded" --unguarded
python -m cfsd.geometry.tests.round3_checks "$work/rig2" "$work/ref30" "$work/ref5" "$work/unguarded" "$work/checks.json"
```

## 待测、环境及审计

个人 Isaac Sim 版本、真实 /clock 与 TF 序列、传感器标定/深度误差、真实 640×480 下的吞吐与内存、浏览器首绘均未在 D 的本机测量。个人采集统一使用 B 的入口；D 对授权 Rig 仍使用上述 stream 命令。[B 个人录制入口](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/35ec2f605d2ca24ec50f1bf135a9f81bd6f6386a/reports/DIY-B/round3/HANDOFF.md)

运行中遇到两个可恢复的问题。`python -c 'import rosbags'` 返回 `ModuleNotFoundError: No module named 'rosbags'`，以私有 venv 安装 rosbags 0.11.3 后协议包通过。初版 Linux 内存探针尝试 `Path('/proc/self/task/6113/children').read_text()` 返回 `[Errno 2] No such file or directory: '/proc/self/task/6113/children'`。改为读取独立进程组的 /proc/*/stat，第一个不可用读数已舍弃，所有列出的样本均有实测非零 RSS。

仓库代码保留 Apache-2.0、根 LICENSE、NOTICE 与 LICENSES.md。B 的合成像素、轨迹、参考深度由已署名的生成器创建，协议包只封装自产观测；个人场景和原项目影像未分发。NumPy 使用 BSD-3-Clause 等发行包所列许可，Pillow 为 HPND，rosbags 为 Apache-2.0，独立读回的 plyfile 为 GPL-3.0-or-later，Niantic SPZ 使用 MIT。解码器、第三方库和权重未随 D 包再分发。全部开发、安装与测试均在私有 CPU 工作目录；未访问实验室、GPU 或实车。

[代码、报告与交付物的文件清单及哈希](FILES.sha256) 包含本轮累计差异的所有现存文件，自身由 Git 对象标识。各 ZIP 的内部文件另列在入口表。首批提交曾带入 7 个本轮生成的 Python 字节码缓存，在后续提交中已清除。相对开发基线无净删除、无合并；首、二轮报告完整保留。核验以下命令，并用 git rev-parse HEAD 取得所检出的报告提交。

```bash
sha256sum --check --status reports/DIY-D/round3/FILES.sha256
git log --reverse --format='%H %s' 696c745..HEAD
git diff --name-status 696c745..HEAD
git diff --exit-code 696c745 HEAD -- . ':(exclude)cfsd/geometry/**' ':(exclude)reports/DIY-D/round3/**'
git diff --exit-code f85a15b HEAD -- . ':(exclude)cfsd/geometry/**' ':(exclude)reports/DIY-D/**'
```
