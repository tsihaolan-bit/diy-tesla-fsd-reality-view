# DIY-P0-E-003 · 同步回放、首帧与交互就绪测量

Agent E · v3.0 · 任务提交 `d01442f415bb9763325c06d8535fe59bf5227397` · 开发基线 `b797bfd8e08373e26faa070785b87334623347b7` · 成果分支 `exec/diy-e-viewer`。首发提交 `c10743b4388245658ba8ce3064288d090a29bca8`，最终验收代码 `73771365c5b470705b47589d85ca16d9eb1b18f9`，报告提交可运行 `git log -1 --format=%H -- reports/DIY-E/round3/RESULT.md` 查询。[首发复跑入口](HANDOFF.md) · [第二轮报告](../round2/RESULT.md)

同步回放入口 `/sync` 将原片和重建并排显示，原片相机独立选择。浏览器使用十进制纳秒与 BigInt 保留每次曝光、所选截止和 D 几何自身截止，几何年龄为同一录包时钟内的差值。传感器有缺帧时原片区明确显示缺帧。侧视标明为生成几何；它不会切换或填补原片。

## 验收

| 项目 | 结果 | 实测 |
| --- | --- | --- |
| B 第二轮整段 + D 第二轮 | PASS | 300 个回放时刻、593 张原片、6 个独立截止几何；首槽曝光到回放截止 7 ms。跟随、侧视、播放、暂停、末帧回到开头通过。 |
| 历史几何与原片缺失 | PASS | 第 125 槽前相机缺帧，左原片 `left-0125` 可选。第 126 槽的几何截止仍为 `1800000011507000123`，年龄 100,000,000 ns；实际原片为 `left-0126`。 |
| 模拟断链与 Chromium 离线 | PASS | 两种状态同时开启；时间轴和相机选择锁定，仍显示断链前的 `left-0126`、曝光时间及几何截止。64×40 RGBA 像素 SHA-256 前后均为 `5ad1ad95bd93c7d20be08d56604eac7f6e2846b91d2f460b1cb0bbcfcb8bd93f`，并与 B 文件解码后的像素相同。 |
| 负例与恢复 | PASS | 人为拦截 `left-0144` 时解码 592/593 张，整段就绪事件保持未发出。解除拦截后 593/593，几何 6/6，有效切视角并发出就绪事件。 |
| D 第三轮首块 + B 全索引 | PASS | D 几何和 `front-0000` 同在 `1799999999000000123` ns 可见，`left-0000` 只在晚 7 ms 的时钟域组截止后可用。用单帧前相机输入也能绘出侧视，侧视保持生成标识。 |
| B 第三轮 5 秒前相机 Rig + D 第三轮首块 | PASS | 50 张原片、1 块几何及切侧视就绪。独立用这个 Rig 重跑 D 首块得到原发布 SPZ 的相同 SHA-256，均为 1,690 点。 |
| B 上轮全索引 + D 第三轮整段 | PASS | 307 个回放时刻、593 张原片、7 个几何截止；整段就绪，0 个外部请求、0 个页面异常。首个前相机有效帧的几何和原片同截止。 |
| A 第三轮工具联调 | PASS | A 固定发布工具重跑 B→D→E 的 5 秒双相机前缀，50+50 张。其浏览器脚本使用原观察台入口自测原片与切视角。新 `/sync` 事件接口另已交接给 A。 |
| 第二轮第 100 槽的冷启动跟随视角 | 未确认 | 有一次冷启动跟随未在读回窗口内确认，切侧视后读到 5,598 个几何变化像素。该次按已绘出几何计入 6/6。 |
| 真实 Isaac 录包、同批视频 | 待测 | 截止验收未收到授权 Isaac 原录包。真实录包的身份、Isaac Sim 版本、采集来源、时钟与真值使用声明均待验证，A 的同批真实录包视频也待测。[B 第三轮报告](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/b256848ae462e9924ffaca8363f22aff8759d51a/reports/DIY-B/round3/RESULT.md) |

[跟随](evidence/01-follow.png) · [侧视](evidence/02-side.png) · [缺前相机](evidence/03-missing-front.png) · [断链](evidence/04-offline-retains.png) · [仅前相机时的生成侧视](evidence/05-D-round3-front-only.png)

## 固定输入、采集使用与跨组 SHA

共有源 `diy-b-turn-occlusion-full` 为种子 42002 的程序合成记录，64×40，名义每相机 10 Hz。原始清单 SHA-256 为 `1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad`，已经逐文件校验。建图输入仅含发布录制的观测、标定、提供的合成位姿与合成传感器深度。D 第三轮整段重建消费前向帧，左相机原片独立用来回看。保留的评测真值、留出相机数据和场景资产未作为本轮重建输入。来源时钟为 `diy_b_synthetic_sensor_ns`，无采集 UTC 映射。

| 固定交付 | 实际使用提交 | 同数据的结果或哈希 |
| --- | --- | --- |
| B 第二轮完整 Rig | `042d50156d5b685d25966286765bb8a2873ae8ba` | 上述共有源；同步索引 SHA-256 `39540dec787597f0d1cedd3d3622f7d8760442fc4ccb77c0773344b9c5b2a480` |
| D 第二轮几何 | `82a03ae22b8dcaff94b27e5fd80be695339f0a5c` | 共有源，Web 索引 SHA-256 `fe544283f27ee38e4f091393d1de2777edf60649100242cf240872b75d97f6fc` |
| D 第三轮首块 | `ebb94d5e79329c910cc65648a30dcd8efd1c0d37` | 共有源首曝光；SPZ SHA-256 `661bee10cd9c821f256fa8fe09f4b2637a5ff50a729c7e1fede3534a8254a608` |
| B 第三轮首批 | `35ec2f605d2ca24ec50f1bf135a9f81bd6f6386a` | 同父录包；B 的前视前缀逻辑输入 SHA-256 `3848891c011f604f9f99dc63e0d3e4d5634dddfef9e63c540456551bcc40ec7a`，Rig 文件清单 `7fcdc6687f0609ef1e1f7b5625b18d289f52fcfc62dcf4306281c7caa835571b` |
| D 第三轮整段 | `4ad0eb2d528f57125785a9fcdfec70d8d25d2090` | 共有源，整段包 SHA-256 `046453698e123b79372d89fef4371663ee3bb05bdde21391264a50c6a3e5270c`，Web 索引 `0c135f41edc75418caa2a94d94ede70ac1a595c3248893f0fa0f9a3b7192e718`；852 文件逐项核验。 |
| A 的离线依赖包 | `a89dbb8a4675a2e67865d19be232d70e0986a976` | 包清单 SHA-256 `78511f4687dc7604162d3ba5abb82ab5ed86021d65b2931b8aa6a866da107493`；全部匹配。 |
| A 第三轮端到端工具 | A `68eee0c1dcb81b5be76363ece162120b735ce5c3` · B `22defd75b53ae9251b6a07d4a6e7f05f394b2a16` · D `dd92ce677cd34edb308c7ed59e9aa8e134f2f8a2` · E `d2f7181b50caf15295b6fa02a1705890dc443746` | 同父录包，A 的双相机前缀 SHA-256 `1cac5b0438aeab4cb7ab477dfcfaec29a0ced562c56d3581a9c91ee1f1d317ff`，Web 索引 `91c16d8419a3f3d98076bfa01c49d395f9fd23bb6689ad903ba134649f0f6267`。 |

B 全索引、B 第三轮首批、D 首块旁附输入的 `front-0000` 解码 RGBA SHA-256 均为 `1c98ac129d3c9acc141eddca4b0951ae8a098c5524c3fd6f4a1c5caddb412862`。B 首批按其规范化记录显示独立前缀哈希。浏览器联调在表内所示固定版本上完成。[输入校验](evidence/input-checks.log) · [B→D 首块复跑事件](evidence/b-first-d-rebuild.jsonl) · [A 复跑回执](evidence/a-5s.json)

## 计时方法和限制

私有 CPU 软件 WebGL2，Chromium 156.0.8078.79、ANGLE SwiftShader、1120×785 视口、DPR 上限 .35，局部画布 177×109。首绘在可见 iframe 的浏览器渲染帧之后，比较开启和关闭 Spark 时的实际 WebGL RGB 读回。至少一个像素的任一颜色通道变化超过 1 才记录事件。侧视另核对相机眼点发生变化。选择和读回确认时间来自同一页面 `performance.now()`；曝光与截止来自录包时钟。CPU 读回会阻塞并包括排序和浏览器调度，不能代表屏幕扫描输出或硬件 GPU 的时延。测试记录分别标明 UI 操作、故障注入和直接验收。

| 场景 | 导航到首绘 | 首次切侧视请求到读回 | 导航到整段就绪 |
| --- | ---: | ---: | ---: |
| 第二轮 30 秒交互与故障恢复 | 4,326.2 ms | 1,013.9 ms | 47,149.6 ms，含 UI 与故障注入 |
| 第二轮 30 秒直接验收 | 4,463.5 ms | 769.1 ms | 87,743.4 ms，含第 100 槽跟随超时与侧视确认 |
| B 第三轮 5 秒前视 + D 首块 | 4,091.2 ms | 646.8 ms | 5,050.6 ms |
| D 第三轮 30 秒整段 | 4,826.8 ms | 612.6 ms | 41,457.7 ms |

D 第三轮整段首绘的选择时间为导航后 523.3 ms，同一页确认绘制在 4,826.8 ms。首块有效几何改变 1,241 个像素，侧视改变 2,309 个像素。全段检查从 4,868.4 ms 开始，历时 36,589.3 ms 后发出整段就绪事件。A 单独工具测得首块写出从建图开始计 253.578 ms，离线开始到首绘 10,107.042 ms，切视角 1,066.192 ms。该 A 样本使用自身原入口与同主机单调时钟。[D 整段原始事件](evidence/stream.json) · [第二轮直接验收](evidence/clean.json) · [A 计时 CSV](evidence/a-5s-timings.csv)

## 复跑

按 [交接入口](HANDOFF.md) 准备 B 全录包、A 锁定依赖和 D 固定包。私有 Git 对象库已装入表中的固定提交时，可提取第三轮产物。以下命令使用新的私有输出目录。

```bash
export R=/workspace/scratch/diy-e-r2
export V=/workspace/scratch/diy-e-r3
G="$R/peers.git"
mkdir -p "$V/d-first" "$V/d-stream" "$V/b-first"
git -C "$G" archive ebb94d5e79329c910cc65648a30dcd8efd1c0d37 reports/DIY-D/round3 \
  | tar -x -C "$V/d-first"
git -C "$G" show 4ad0eb2d528f57125785a9fcdfec70d8d25d2090:reports/DIY-D/round3/full.zip > "$V/d-stream/full.zip"
git -C "$G" show 4ad0eb2d528f57125785a9fcdfec70d8d25d2090:reports/DIY-D/round3/full-files.sha256 > "$V/d-stream/full-files.sha256"
unzip -q "$V/d-stream/full.zip" -d "$V/d-stream/scene"
(cd "$V/d-stream/scene" && sha256sum -c --status ../full-files.sha256)
git -C "$G" show 35ec2f605d2ca24ec50f1bf135a9f81bd6f6386a:reports/DIY-B/round3/first-5s-rig.zip > "$V/b-first/first-5s-rig.zip"
unzip -q "$V/b-first/first-5s-rig.zip" -d "$V/b-first"
(cd "$V/b-first/rig" && sha256sum -c --status SHA256SUMS)
```

分别起服务后可打开 `http://127.0.0.1:18785/sync?dpr=.35`。

```bash
export R=/workspace/scratch/diy-e-r2
export V=/workspace/scratch/diy-e-r3
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=
F="$V/d-first/reports/DIY-D/round3/first"
python3 -B -m cfsd.viewer.serve --offline --port 18785 --a-package "$R/a-demo" \
  --b-capture "$R/full-admitted" --d-export "$R/ref-D/reports/DIY-D/round2/common-full"
python3 -B -m cfsd.viewer.serve --offline --port 18786 --a-package "$R/a-demo" \
  --b-capture "${F}-input" --d-export "$F"
python3 -B -m cfsd.viewer.serve --offline --port 18787 --a-package "$R/a-demo" \
  --b-capture "$R/full-admitted" --d-export "$F"
python3 -B -m cfsd.viewer.serve --offline --port 18788 --a-package "$R/a-demo" \
  --b-capture "$R/full-admitted" --d-export "$V/d-stream/scene"
python3 -B -m cfsd.viewer.serve --offline --port 18789 --a-package "$R/a-demo" \
  --b-capture "$V/b-first/rig" --d-export "$F"
```

```bash
python3 -B -m unittest discover -s cfsd/viewer/tests -v
node --test cfsd/viewer/tests/state.test.mjs
DIY_R3_FULL=http://127.0.0.1:18785 DIY_R3_FIRST=http://127.0.0.1:18786 \
DIY_R3_JOINED=http://127.0.0.1:18787 DIY_R3_CLEAN=http://127.0.0.1:18785 \
DIY_R3_STREAM=http://127.0.0.1:18788 DIY_R3_B_FIRST=http://127.0.0.1:18789 \
DIY_R3_OUT="$V/evidence" node cfsd/viewer/tests/round3.cjs
```

A 的验收命令在其固定 SHA 的干净 Git 检出中运行，`$R/peers.git` 已装入表中的固定对象。

```bash
python3 -B -m cfsd.repro.e2e --recording "$R/full" --root "$V/a-e2e-5s" \
  --a-package "$R/a-demo" --git-store "$R/peers.git" \
  --b-sha 22defd75b53ae9251b6a07d4a6e7f05f394b2a16 \
  --d-sha dd92ce677cd34edb308c7ed59e9aa8e134f2f8a2 \
  --e-sha d2f7181b50caf15295b6fa02a1705890dc443746 \
  --durations 5 --repeats 1 --dpr .35 --viewport 1120 785
```

## 失败记录、许可与保护

- 早期软件冷启动验证第 100 槽在跟随和侧视的读回窗口内都未获可见像素，返回 `geometries_drawn: 5`、`ready: false`。运行命令为 `DIY_R3_CLEAN=http://127.0.0.1:18785 DIY_R3_STREAM=http://127.0.0.1:18788 DIY_R3_OUT=/workspace/scratch/diy-e-r3/browser-final node cfsd/viewer/tests/round3.cjs`。增加软件排序确认时间并降低重复阻塞读回频率后复测。[原始断言及事件](evidence/early-readback-timeout.log)
- 第一次从 A 的源码归档运行 `python3 -B -m cfsd.repro.e2e`，A 的 `git rev-parse HEAD` 返回 128，原始错误 `fatal: not a git repository (or any of the parent directories): .git`。改用固定 SHA 的干净 Git 检出后通过。[原始错误](evidence/a-startup-retry.log)
- Python 17 项、Node 状态机 9 项通过。冻结校验 251 个已列文件，0 个异常。提交范围只含 `cfsd/viewer/` 与 `reports/DIY-E/round3/`，提交历史无合并，保留前两轮报告。[测试日志](evidence/unit.log) · [完整路径](FILES.txt) · [输出证据哈希](evidence/SHA256SUMS)
- 原项目与扩展沿用 Apache-2.0，浏览器依赖 Three.js 0.180.0、Spark 2.4.0 为 MIT，Playwright 1.62.1 为 Apache-2.0，Chromium 使用安装发行版许可。合成资产来自 B/D 项目交付，报告仅包含本轮页面证据和计时。[组件说明](../../../cfsd/viewer/NOTICE) · [仓库许可](../../../LICENSES.md)
