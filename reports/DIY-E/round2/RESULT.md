# DIY-P0-E-002 · 多相机历史回放台、弱网交互与可选增强图层

交付了多相机原片选择、独立截止几何、按类别显示的 D/C 对照、视频掩码同步和可下载的观察会话。CPU 软件 WebGL2 跑通 B 的 30 秒共同记录、D 的六个截止快照和 C 的发布包，断连保留与重连乱序拒绝通过。录制、增强与链路测试分别标明程序合成、CPU mock 和网络模拟，真实传感器、现场通信、GPU 及实车控制未验证。

- Agent E，任务 v2.0，任务提交 **59cee583c39460ca79cb0ae8ce848b682fb5195e**，任务文件对象 670f4c39a16fac8e6b1257749a77d4c1d4f6407f。
- 本轮开发与差异基线 **e3e72fd1588686847143d99f2f678becc3eddbb4**，成果分支 **exec/diy-e-viewer**。首发入口 1002e349ba8542d72f91c9d871a3137b6720bd84，增强、掩码及会话 01674670aa52625bf58da309f7fecfa039cd1bb2，正式录制哈希与坐标复核 dd1ae76661f374b97a9a957997b7868a53f1d6c9。报告提交用 git log -1 --format=%H -- reports/DIY-E/round2/RESULT.md 查看。
- 2026-12-01（UTC+08:00）。私有 Codex Cloud CPU，5 核。Python 3.12.14、NumPy 2.3.5、Pillow 13.0.0、Node 24.22.3、Playwright 1.62.1、Chromium 156.0.8078.79、FFmpeg 7.1.5。Three.js 0.180.0、Spark 2.4.0。Chromium 标识 ANGLE SwiftShader 软件 WebGL2。
- [启动与 A 交接](HANDOFF.md) · [完整差异路径](FILES.txt) · [测试原始输出](TEST_LOG.txt) · [首轮报告](../RESULT.md)

## 验收

| 项目 | 状态 | 实测 |
| --- | --- | --- |
| 同一 30 秒记录从参数入口和 v2.0 文件入口开始，抽查首、中、末 | PASS | 两个 HTTP 目录逐字段相同，浏览器核对原片相机、快照、源帧、精确曝光及源坐标系。独立 D 与带 B 附件的读取另核对矩阵、相机、曝光及截止。 |
| 缺前相机、原片方向和旧来源 | PASS | 全段第 125 槽和短片均只提供有效左图。rosbag、isaac、waymo 以无图片的协议用例经过读取器，B 的正式旁路另验证程序、目录容器、合成三个来源字段。[缺口](evidence/01-missing-front.png) |
| 实际 D→C→E | PASS | 核验 C 索引绑定的 121 项 D 文件 SHA。整段 6 快照、18 视角，首个跟随修复掩码有 603 个不同像素，整段补全掩码为空。C 首发包对旧 D 跟随视角实测 290 个补全像素。[修复](evidence/02-verified-c-repair.png) · [补全](evidence/04-verified-c-completion.png) |
| B 多帧 PNG 掩码与媒体 PTS | PASS | E 的四帧测试视频经 B 的发布版规范化器、校验器，浏览器按 PTS 取 0 → 2 → 1，实查掩码像素 255 → 255 → 0。[掩码](evidence/05-b-mask-pts.png) |
| 断连、重连乱序、快速寻帧、本地草稿和会话 | PASS | 遍历所有保留关键帧，断连保持当前画面，重连后的过期结果丢弃。草稿含相机、源帧、视角、快照、源世界和 30 秒到期值。导出文件在浏览器生成。[断连](evidence/03-offline-retains.png) · [实际下载的会话](evidence/session.json) |
| A 本轮原版包离线回放与 E 复用 | PASS | 使用 A 的 prepare、verify、replay 入口实际打开原版轻量回放，55,000 splats。E 复用 A 的锁定 vendor 包并拒绝外部页面请求。 |
| A 自己的传感器打包黑盒入口 | PASS | A 的 sensor_replay prepare、verify、replay 重建同一份 30 秒输入，核验其 Web index 与六个 SPZ 包的静态文件和 D 发布物逐字节一致。浏览器在 A 入口核对四个时点及缺前相机的原片。[A 回放](evidence/06-a-sensor-replay.png) · [哈希对照](evidence/a-sensor-match.json) |
| 真实传感器、现场网络、GPU 和实车 | 未做 | 本轮 CPU 私有环境。 |

## 固定输入与跨组 SHA

| 交接 | 精确提交 | 数据哈希或对应证据 |
| --- | --- | --- |
| B 共同录制 | 23bee7a80ff6e35a035eb8e0d43dc34d2b79660e 首发，042d50156d5b685d25966286765bb8a2873ae8ba 的正式准入 | full 的 SHA256SUMS 清单哈希 1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad，short 为 f1296f5d5c302b0a68b8bc3d146de9f52828d12a476970de5a1ac919a3019da9，均逐文件核验。 |
| D→E / D→C | 82a03ae22b8dcaff94b27e5fd80be695339f0a5c 的 common-full、common-short | full build index fe544283f27ee38e4f091393d1de2777edf60649100242cf240872b75d97f6fc，300 槽轨迹 cb63a5cf6d7fb35bafda9ac0c8a154bd8329fe52e985820d8e18736b6f36613c。 |
| C→E | c8ab0e80bced526fe03b026e58121e270cfdad6e 的 common-full 和 handoff | full index 1e6043f05f91f793e1a0f3cad74953378b4c24e86cedd888c89dc86eb8684dfd。C 首发的非空补全对应 D f7abdefdb0f62c83252b9c1f98ac3263e2da1582 的 yard。 |
| A→E | a89dbb8a4675a2e67865d19be232d70e0986a976 | 原版离线包清单 78511f4687dc7604162d3ba5abb82ab5ed86021d65b2931b8aa6a866da107493，vendor 锁 8370fe740ee2b508b0c87a0031e1417f0a343c05c8dfcd7abe5295cea497cdf1。 |
| A 锁定 B→D→E | A 0b9196556cab374ee6a65f90cf6ac5b3db30b6c7，B 22defd75b53ae9251b6a07d4a6e7f05f394b2a16，D dd92ce677cd34edb308c7ed59e9aa8e134f2f8a2，E 01674670aa52625bf58da309f7fecfa039cd1bb2 | B 录制清单同为 1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad，Web index 同为 fe544283f27ee38e4f091393d1de2777edf60649100242cf240872b75d97f6fc。 |
| B v1 视频结果 | 23bee7a80ff6e35a035eb8e0d43dc34d2b79660e 的规范化 CLI，首轮 B 53a8dea4ff63d9538ea22c1a03e803792a5731b9 的正式 8×6 Rig | B 规范化结果 JSON 哈希 ef1820d7e340eabd62ad8b0bd1d602e9cc89c3275556d7d3cf1c6d222abb7399，视频像素为 E 程序生成的格式测试。 |

种子 42002，每机位名义 10 Hz，B 原始分辨率 64×40。前机位 293 张，左机位 300 张，正常偏移 7 ms。D 发布轨迹保留全部 300 槽的索引，Web 缓存保留 0、100、125、132、200、299 槽，E 按此浏览，时间轴末端 29.9 s。B 的 33 ms 负例在 20 ms 严格准入下返回 2，发布目录为空缺。

B 的已知点取 short 的 left-0118、像素 (32,30)、轴向深度 5.553 m。通过 D 的世界相机矩阵和 E 的本地到源世界变换得 [1017.5371185878946, −69.02001696790525, 21.000071428571427] m，与 B 预期相差 6.029155041345696e-13 m。[坐标输出](evidence/coordinates.json)

## 实测时间

浏览器 1120×785，DPR 上限 .35，软件 WebGL2。客户端分开记录模拟链路回调等待、renderer 就绪、准备（含媒体）及到激活的总时间。数据年龄按独立时钟记录。共同记录没有可证明的采集 UTC 映射，值为 null。独立的 `metrics.json` 汇总冷、热样本，原始会话记录失败状态、当前缓存量及过期事件。缓存上限为 2 个 renderer、12 个快照、40 个媒体元素，热激活仍可能等待软件绘制。渲染与网络模拟用时均为本机测量，建图和 mock 推理不是该时长的一部分。[计时对象](evidence/metrics.json) · [会话](evidence/session.json)

正式样本共 19 次已记账请求，15 次确认、4 次过期丢弃、0 次超时、解码失败或模拟丢包。冷准备 10 次，总用时中位数 5944.100000000559 ms，渲染器就绪中位数 3913.5 ms，模拟链路等待中位数 1753.2999999998137 ms。热快照命中 5 次，总用时中位数 10.099999999627471 ms。A 重跑的 B 采集生成 4453.277 ms、D 建图 13958.376 ms、Web 导出 2638.83 ms，计时来自其 CLI 命令日志。

## 复现

在 E 根目录设置私有路径 R，各组固定版放到 ref-A、ref-B、ref-C、ref-D，首轮 D 放到 ref-D1。每条 server 命令在单独终端运行。安装仅须私有 Python 依赖和 A 锁定 vendor 文件，版本见前文。

~~~bash
export R=/workspace/scratch/diy-e-r2
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=
for i in short full; do
  (cd "$R/ref-B" &&
    python3 -m cfsd.sensors.capture_sequence --variant "$i" --seed 42002 --output "$R/$i" &&
    python3 -m cfsd.sensors build-recording --manifest "$R/$i/capture.json" \
      --calibration "$R/$i/calibration.json" --output "$R/$i-admitted" &&
    python3 -m cfsd.sensors validate-recording --data "$R/$i-admitted")
  (cd "$R/$i" && sha256sum -c SHA256SUMS --status && sha256sum SHA256SUMS)
done

(cd "$R/ref-A" && PYTHONPATH=/workspace/scratch/diy-e-run/python \
  python3 -B -m cfsd.repro.offline prepare --profile small --root "$R/a-demo")
(cd "$R/ref-A" && python3 -B -m cfsd.repro.offline verify --root "$R/a-demo")
(cd "$R/ref-A" && python3 -B -m cfsd.repro.offline replay --root "$R/a-demo" --port 8817)

D="$R/ref-D/reports/DIY-D/round2"
C="$R/ref-C/reports/DIY-C/round2"
python3 -m cfsd.viewer.serve --d-export "$D/common-full" --b-capture "$R/full-admitted" \
  --c-results "$C/common-full" --a-package "$R/a-demo" --offline --port 8797
python3 -m cfsd.viewer.serve --library "$R/full-admitted-replay.json" \
  --a-package "$R/a-demo" --offline --port 8796
python3 -m cfsd.viewer.serve --d-export "$D/common-short" --b-capture "$R/short-admitted" \
  --a-package "$R/a-demo" --offline --port 8793
python3 -m cfsd.viewer.serve --d-export "$R/ref-D1/reports/DIY-D" \
  --c-results "$C/handoff" --a-package "$R/a-demo" --offline --port 8794
~~~

v2.0 库文件见 [HANDOFF.md](HANDOFF.md)。整段三项相对路径为 ref-D/reports/DIY-D/round2/common-full、full-admitted、ref-C/reports/DIY-C/round2/common-full。short-admitted-replay.json 使用 common-short、short-admitted，省略 C。实际浏览器短片服务用了首次 B v2.0 的 short-rig，坐标核验用同一录制的 short-admitted。

~~~bash
P=/workspace/scratch/diy-e-run
python3 -m cfsd.viewer.tests.video_fixture --snapshot "$P/b-sample/multi-rig/snapshot.json" --output "$R/video-legacy"
PYTHONPATH="$R/ref-B:$PWD" python3 -m cfsd.sensors normalize-result \
  --result "$R/video-legacy/view_result.json" --snapshot "$P/b-sample/multi-rig/snapshot.json" \
  --output "$R/video-normalized"
python3 -m cfsd.viewer.tests.b_library --b "$P/b-sample/multi-rig" --d "$P/d-from-b" \
  --output /workspace/scratch/diy-r2-video-replay.json --view-result "$R/video-normalized/view_result.json"
python3 -m cfsd.viewer.serve --library /workspace/scratch/diy-r2-video-replay.json \
  --a-package "$R/a-demo" --offline --port 8795
python3 -m unittest discover -s cfsd/viewer/tests -v
node --test cfsd/viewer/tests/state.test.mjs
python3 -m cfsd.viewer.tests.verify_handoff --raw "$R/short" --capture "$R/short-admitted" \
  --d-export "$D/common-short" --replay "$R/short-admitted-replay.json"
DIY_R2_INPUT_SHA=1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad \
DIY_R2_DIRECT=http://127.0.0.1:8797 DIY_R2_LIBRARY=http://127.0.0.1:8796 \
DIY_R2_SHORT=http://127.0.0.1:8793 DIY_R2_COMPLETION=http://127.0.0.1:8794 \
DIY_R2_VIDEO=http://127.0.0.1:8795 \
DIY_R2_A='http://127.0.0.1:8817/viewer3d.html?d=synth-lite&car=0&play=0&dpr=.40' \
DIY_R2_OUT="$R/browser-r2-admitted" node cfsd/viewer/tests/round2.cjs
~~~

A 原版包准备完成后，用其正式传感器入口运行独立黑盒测试。

~~~bash
(cd "$R/ref-A" && python3 -B -m cfsd.repro.sensor_replay prepare --variant full \
  --root "$R/a-sensor" --demo-root "$R/a-demo")
(cd "$R/ref-A" && python3 -B -m cfsd.repro.sensor_replay verify --root "$R/a-sensor")
(cd "$R/ref-A" && python3 -B -m cfsd.repro.sensor_replay replay --root "$R/a-sensor" --port 8826)
DIY_R2_A_SENSOR=http://127.0.0.1:8826 DIY_R2_OUT="$R/browser-a-sensor" \
  node cfsd/viewer/tests/round2.cjs
~~~

## 偏差与保护

- 开发中 C 浏览器断言把可重叠的区域统计相加，输出原始错误 **'603' !== '957'**。按发布 PNG 直接计数后用 603。早期 A vendor 校验遗漏包作用域的 @ 字符，错误为 **Use a portable relative asset path**。添加受目录边界约束的兼容读取并复跑。
- D 的早期成品带世界变换矩阵，若未提供 B 旁路，绝对源坐标系名称显示未知。已有矩阵仍可验证已知点。时间映射同样只在显式资料足够时使用。
- 仅提交 cfsd/viewer 和 reports/DIY-E/round2。A vendor 及 MIT 许可位于私有运行目录，报告图片使用 B/D/C 的程序数据和原版占位车。保留根目录原版 Apache-2.0 与 [模块 NOTICE](../../../cfsd/viewer/NOTICE)。无新增权重、数据集或原车 GLB。
- Challenger 冻结检查输出 **OK: 251 listed files checked, 0 problems**。Challenger 51e79aa6a22c41a235eb5aaa765491e65f0dc685、NVS-E 81ef396808d1e64e6da3e4cce1fd95c9b4fa211f 与 localplanner 0e1fd0fff12f9fff7d55b174efd88a19e0cb7487 均是只读核对。MAINLINE 审核独立进行。
