# DIY-P0-C-001 · 低显存图像修复与异步增强

Agent C 交付了一个可关闭的异步关键帧增强器，E 可以单独读取原始几何、增强图、参考关键帧以及修复和补全掩码。固定合成序列上，10 项 CPU 测试通过，支持区像素的平均绝对误差从 8.2931 降至 4.9936，按静态点跟踪的闪烁从 11.1199 降至 5.5041。真实 Difix/NF 的画质、约 12 GB 笔记本峰值、与 D/E/F 的实际联调仍待验证。

## 任务与交付账

| 事件 | 状态及凭据 |
|---|---|
| 正式发布 | MAINLINE 的 taskC，v1.0，提交 `31a90ab49253292d50fef8259a23235704ec14cc`，tasks/TASK.md 及 tasks/HISTORY.md |
| 领取 | Agent C 在本聊天回报任务号、版本、固定基线、成果分支 |
| 开工 | 私有独立检出，确认指定成果分支当时不存在，直接从 `f85a15bfb09632c1699358f60fde584cc8795bbe` 建立 `exec/diy-c-enhance` |
| 工程交付 | `8c61f617d4d9c5b41802ff43a2cc38454197168a`，代码、测试、原始记录和样例 |
| 报告交付 | 第二次提交仅加入本 RESULT.md，提交主题为“DIY-C: 提交正式验收报告与范围审计”；完整报告提交 SHA 见聊天回执，亦可用下方 git log 命令读取 |
| 通过审核 | 未做，待 MAINLINE 独立验收 |

## 验收

| 项目 | 状态 | 可复核证据 |
|---|---|---|
| 消费 RGB、深度、相机、两种掩码及带时钟的快照；提供可选输出 | PASS | sample/geometry.json、sample/view.json，两者独立可读；纳秒为字符串 |
| 原图、关闭、CPU mock、失效回退四路同输入对照 | PASS | metrics.json；关闭和失效后的帧与原图逐像素相同 |
| 乱序、过期、忙队列、快照切换、在途结果、异常后恢复 | PASS | tests.txt；事件门控下只运行序号 0 和 2，等待的 1 被替换；注入 `MemoryError: injected failure` 后恢复 |
| 几何可见性、动态遮挡、未知区来源与自反馈漂移 | PASS | 独立整像素视差/逐像素邻域参考；sample/ 的两个 AI 掩码；metrics.json 中 feedback_static |
| 原图、深度、动态及几何支持掩码在导出前后逐文件相同 | PASS | evaluate.py 对三个输出分支各 9 帧逐字节比对；其中关闭和过期都保留原始图像 |
| 异步非阻塞入口、等待/计算分计、画面差异、闪烁与预算 | PASS | nonblocking.json、metrics.json、下表与模块 README |
| 原版模型路径与约 12 GB 对照准备 | PASS | laptop.py 的 CLI 及 README 中分辨率、精度、OOM 顺序；CPU 只检查 --help |
| 真实权重、实际 VRAM、实拍画质及 D/E/F 联调 | 未做 | 使用了同格式合成替身；GPU 峰值与真实权重指标为 null |
| 冻结底座、提交路径、环境边界 | PASS | 251 个登记文件、0 个问题；审计命令和完整变更清单见下 |

## 固定输入、实测与偏差

Python 3.12.14、NumPy 2.3.5、Pillow 13.0.0，云端 CPU 单工作线程。fixture.py 以种子 4217 生成 9 帧 48×32 的平面和移动前景，相机每帧横移一个背景像素。深度变化、前景遮挡、静态孔洞与独立 RGB 噪声均已知。按相对路径排序将文件路径及原始字节送入 SHA-256，输入指纹为 `a1fb0e3a7a180cd8858c5ab5b40d1cbdc24b9c7f2206a7362661dc35e5b1bc01`。真值只进入评分器。

| 路径 | 支持区对真值 MAE | 未知区对真值 MAE | 对原图 MAE | 静态点闪烁 MAE |
|---|---:|---:|---:|---:|
| 原始几何 | 8.293130 | 103.103215 | 0 | 11.119885 |
| 关闭增强 | 8.293130 | 103.103215 | 0 | 11.119885 |
| 异步 CPU mock，关键帧 0/3/6 | 4.993594 | 79.565144 | 6.521973 | 5.504129 |
| 过期回退，关键帧 0 后停止提交 | 8.293130 | 103.103215 | 0 | 10.923757 |

单位为 8 位 RGB 灰度级，数值越低越好；metrics.json 保留完整精度。图像差异评估帧 1–8，闪烁实测 8 个相邻转换；以真值已知的一个像素视差跟踪，仅保留两帧均为静态且有支持的像素。回退组的 1–8 帧全为原图，它的首个转换仍包含已增强的预热帧 0，因此闪烁略有不同。未知区指标使用合成真值评分，AI 补全的像素仍缺少几何支持。

首次试验把旧关键帧的修复残差加到新帧；由于两帧噪声独立，支持区 MAE 上升至 9.326435。最终实现对通过双侧可见性检查的关键帧颜色与当前原图做 1:1 混合。静止输入反复自反馈 32 次，相对第一次输出的 MAE 为 13.362560；每次以同一几何原图预测时该差异为 0。该实验验证了防止误差累积的输入边界，对应正式模型的漂移幅度仍未知。

![第 3 帧，依次为几何、增强、修复、补全、几何支持及动态掩码](comparison.png)

### 耗时与预算

| mock 关键帧 | 等待 ms | CPU 计算 ms |
|---:|---:|---:|
| 0 | 0.035654 | 1.268751 |
| 3 | 0.055555 | 0.450404 |
| 6 | 0.093783 | 0.435943 |

等待从接受提交计到工作线程开始；计算含模型替身和结果副本。显示路径单计，原始记录在 metrics.json。对照采用离线关键帧屏障固定归因；独立非阻塞实跑得到 6 帧增强、1 帧尚无关键帧、2 帧因投影期间关键帧被替换而回退。详细时序会随 OS 调度变化。测试中还用事件主动阻塞后端，核实等待期间立即返回原图。

此微型实验进程的 Linux 峰值 RSS 为 31862784 字节，含 Python、图像编解码、统计及绘图。在线增强器的请求上限是一个在运行、一个在等待，加一个已发布关键帧；离线评分器另行保存各方法的图像。实际显存与真实模型画质留空。笔记本顺序为双方关闭基准 → NF FP16 逐帧 384×216、512×288、768×432 → Difix FP16 单步逐级同尺寸 → 渲染共驻。每级记卡型、开始可用量、首次装载与热请求、allocated/reserved 峰值、输出数和 OOM 原文。首个 OOM 终止该配置，降低分辨率；装载即 OOM 则降级 NF/关闭。C-only 关闭 F，F-only 关闭 C。分辨率是模型工作尺寸，最终还需实际输出分辨率和笔记本数据做同轨迹比较。

## 来源、许可与验证层次

- **本机实测**为合成 CPU 指标、队列行为、原始文件字节、测试和底座哈希。[原始指标](metrics.json) · [测试输出](tests.txt)
- **上游实测引用**仅作背景。REPRODUCE.md 记载 PRO 6000 原版流为 30 FPS、约 10 ms 余量，并记载 12 MB 的 NF 权重及约 2 ms/帧。本轮 48×32 结果不提供对该数字或笔记本吞吐的复验。[固定上游记录](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/f85a15bfb09632c1699358f60fde584cc8795bbe/REPRODUCE.md)
- **工程推断**为优先测 NF 与低分辨率，以及禁止递归反馈和跨遮挡传播。更复杂场景的遮挡边界、材质变化、相机标定误差和长时间异步运行需再测；最近邻投影与固定 50% 混合会在这些情形产生偏差。
- **许可**沿用 DIY 固定基线的 Apache-2.0 源码和根 NOTICE。CPU 使用 NumPy 2.3.5（BSD-3-Clause）与 Pillow 13.0.0（HPND）；数据、真值及图像均为本模块自生成。未来入口引用 rv/difix.py、rv/nf.py。difix_ref、difix_ft.pt、nf.pt 受 NVIDIA 非商业研究/评估条款及 SD-Turbo 的 Stability AI Community License 约束，真实权重版本和哈希应在获准取得后实录。没有取得或重新分发权重、AV2 数据或授权未核实的自车 GLB。StreetNVS、AnyView-DVS 仅登记为对照。[基线许可清单](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/f85a15bfb09632c1699358f60fde584cc8795bbe/LICENSES.md)

## 复现、环境与提交范围

依赖安装范围为空。没有调用包管理器安装、修改全局配置或启动共享服务。Python、NumPy、Pillow 开工/交付查询均为以上版本。新增文件位于私有 DIY 检出，临时完整回放位于 /tmp。旧仓库只读核对得到 Challenger HEAD `51e79aa6a22c41a235eb5aaa765491e65f0dc685`、base 树 `719cda04e62193cf314134a786aeeaead27cb9e0`，localplanner HEAD `0e1fd0fff12f9fff7d55b174efd88a19e0cb7487`，NVS-C HEAD `7407aa5d2149adcb812543d843635cff7bb9506a`。开工、交付两次冻结检查原文均为 `OK: 251 listed files checked, 0 problems`。

```bash
base=f85a15bfb09632c1699358f60fde584cc8795bbe
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
tmp=$(mktemp -d)
python -m unittest discover -s cfsd/enhance/tests -v
python -m cfsd.enhance.evaluate "$tmp/bench"
python -m cfsd.enhance.run "$tmp/bench/input/sequence.json" "$tmp/live" --mode mock
python -m cfsd.enhance.laptop --help
python /workspace/Challenger_localVLM/tools/check_base_hashes.py
git diff --check "$base" HEAD
git log --reverse --format='%H %P %s' "$base"..HEAD
git diff --name-status "$base" HEAD
git diff --exit-code "$base" HEAD -- LICENSE NOTICE LICENSES.md rv rt viewer pyproject.toml
git ls-remote --heads origin refs/heads/exec/diy-c-enhance
```

全量变更如下，均为新增。单独列出 RESULT.md 的提交使工程 SHA 和实际受测版本可以固定引用。

```text
cfsd/enhance/README.md
cfsd/enhance/evaluate.py
cfsd/enhance/exchange.py
cfsd/enhance/fixture.py
cfsd/enhance/frames.py
cfsd/enhance/imaging.py
cfsd/enhance/laptop.py
cfsd/enhance/run.py
cfsd/enhance/tests/test_enhance.py
cfsd/enhance/worker.py
reports/DIY-C/RESULT.md
reports/DIY-C/comparison.png
reports/DIY-C/metrics.json
reports/DIY-C/nonblocking.json
reports/DIY-C/sample/ai_completion.png
reports/DIY-C/sample/ai_repair.png
reports/DIY-C/sample/depth.npy
reports/DIY-C/sample/dynamic.png
reports/DIY-C/sample/enhanced.png
reports/DIY-C/sample/geometry.json
reports/DIY-C/sample/geometry.png
reports/DIY-C/sample/support.png
reports/DIY-C/sample/view.json
reports/DIY-C/tests.txt
```

本轮没有阻塞 CPU 验收的失败。初始目录检查 `ls /workspace/diy-c-private/cfsd` 返回 `ls: cannot access '/workspace/diy-c-private/cfsd': No such file or directory`；按任务授权新建 cfsd/enhance 后继续。GPU 和跨组事项保留为未做。
