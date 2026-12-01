# Agent C · 可选图像增强

入口位于独立的 Python 命名空间，从 DIY 仓库根目录运行。CPU 路径只使用标准库、NumPy 和 Pillow。下面的命令生成一个新的私有输出目录，包含 D 侧合成输入、四路对照的计量结果、E 侧图像和逐帧来源。图像中的空洞有独立的几何支持掩码。

```bash
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
out=$(mktemp -d)
python -m unittest discover -s cfsd/enhance/tests -v
python -m cfsd.enhance.evaluate "$out/bench"
python -m cfsd.enhance.run "$out/bench/input/sequence.json" "$out/live" --mode mock
```

独立生成输入可用 `python -m cfsd.enhance.fixture "$out/input"`。替换 sequence.json 即可消费同格式几何序列。run 的 `--mode off` 全程提供原图，`--key-every 3` 每三张提交一次关键帧，`--max-age 0.25` 指定相对时间允许的最大跨度。默认显示路径立即取最新可用结果。离线对照加 `--wait-at-keys`，使各次运行在相同序号取得关键帧。

## D → C → E

一个 sequence.json 列出同一场景、快照、采集时钟域中的不可变 frame.json 路径。每个 frame.json 引用与自身同目录或子目录下的几何 RGB、光轴深度（浮点 NPY，米）、几何支持和动态掩码（单通道 uint8 PNG，白色为真）。相机为 OpenCV 右/下/前，K 为像素内参，T_cw 表示世界到相机的刚体变换。每行同时记录来源观测 ID、渲染帧 ID、sequence、t、观测截止与最后观测时刻。sequence 是同一显示会话内单调递增的视图编号。输入文件在一次消费期间须保持稳定。

原版 timeline 的 t 仍是相对秒。纳秒时间戳在 JSON 中使用十进制字符串；可选 time_mapping 给出 t_origin_s、采集域 at_origin_ns 和 ns_per_second。本 fixture 用同一个固定快照截止时刻，包含九次先后采集的源观测。输出的完成时刻来自 Unix 时钟；两种域若没有同步标定，不能相减求延迟。等待与计算使用单调时钟。

E 读取每帧 view.json，geometry 指向原图、深度、两种掩码和相机的独立副本；enhanced_rgb 为空时显示 geometry。若有增强，keyframe 标明参考视图及其源帧、观测边界、完成时间和耗时。pixel_masks.ai_repair 标记几何支持区域实际发生的修复，ai_completion 标记未知区域发生的补全；两个都是正片白色掩码。几何支持掩码才决定未知区，补全后仍应叠加未知标记。原始观测 ID 和几何重建来源分别保留，输入的历史/当前确认状态单独传播，增强层标为 unconfirmed。样例可直接从 reports/DIY-C/sample/view.json 读取。此接口只供显示和质量对照。

## 调度、时序和失效

- Enhancer.submit 返回 ticket；view 只调用 CPU 投影/混合或返回原图，不等待模型。每实例限制一个运行作业、一个等待作业、一个发布的关键帧。新请求替换等待作业；旧提交收到 out_of_order。队列不会随帧数堆积。
- 只有宿主的可信场景/快照变更、回放跳转、模式切换才调用 reset；传入新 scope 和 enabled。reset 清理等待项、排序水位和关键帧；以前已在途的作业即使稍后完成也无法发布。关闭用 close 或上下文管理器，等待在途函数返回。生产模型须能正常结束调用。
- 同一关键帧可在静态支持区域修复，在缺测且附近有静态支持时由 mock 给出补全。跨视图只携带一次独立预测。将当前像素按深度反投影至世界，再投到关键帧，验证两侧的支持、动态状态、图像范围及深度（允许差 0.02 m + 2.5%）。以最近邻取样，将合格关键帧颜色与当前原图各取一半。动态和未知区始终保留当前几何。邻域修复只是 CPU 数值替身。
- 不跨 scene/snapshot/clock；拒用未来观测或未来视图。超出相对 t 年龄或自提交起的单调寿命（默认 2 秒），无效区、关闭、失败、未就绪时均返回当前几何。迟到的旧展示请求显式带 out_of_order_view，宿主可按 sequence 跳过输出。每次模型输入都是几何原图；展示结果不再输入模型。异常保留类型与原文，下个新作业可恢复。

## 原版路径与约 12 GB 的笔记本对照

固定 DIY 基线为 f85a15bfb09632c1699358f60fde584cc8795bbe。rv/difix.py 的 Difix 用缓存提示词、1 步、timestep 199、CFG 0；rt/server.py 的 FixWorker 异步发布关键帧，Reprojector 和 TemporalBlend 结合深度与历史。rv/nf.py 的 NeuralFixer 采用带掩码的历史和小 UNet；上游记载长时间自反馈可出现条纹与暗斑。CPU 原型保留最新等待项及几何筛选，并将场景代际、时钟和 AI 像素来源作为显式边界。

| 顺序 | 后端与低分辨率输入 | 精度/历史 | 记录与升级条件 |
|---|---|---|---|
| 0 | 两边都关；固定原始图、相机轨迹与遮挡 | 原始 RGB | 分别保存渲染器常驻峰值、可用显存及原文件哈希 |
| 1 | NF 384×216 → 512×288 → 768×432 | 原版 FP16；逐帧，无自反馈 | 同一组图，新进程记录装载、首次/后续计算、峰值 allocated 和 reserved、正确输出帧数 |
| 2 | Difix 384×216 → 512×288 → 768×432 | 原版 FP16、单步、固定 seed 0，compile 关 | 每三帧取一关键帧；从最小尺寸起逐级测，记录每阶视觉差异、静态跟踪闪烁、关键帧等待 |
| 3 | 与 E 的渲染器共驻，对 F 做独立开关对照 | C-only 时 F 关，F-only 时 C 关；共享 raw/off 基准 | 记录整进程及整卡峰值、GPU 型号、驱动、VRAM 实数、输出尺寸和作业数；跨组未实测 |

约 12 GB 为整卡设计预算；可用额度还需扣除驱动/显示、E 的渲染器与环境常驻。权重下界用参数量×元素字节，工作区还包括 VAE/UNet 中间激活、参考条件、历史、临时缓冲及分配器保留。同一模型固定 batch=1，增大分辨率优先增加激活开销。先核对可用余量，再逐级测同一精度；单独 FP32 数值参考仅在小尺寸且有余量时另行验证，当前包装器采用原版 FP16。遇首个 OOM 保存错误、尺寸、峰值和原图回退，终止该配置；回到上一个可用尺寸，若装载阶段已 OOM 则回到 NF 或关闭增强。预算表的 GPU 实测项当前为空。

以后获准在笔记本运行时，另用原版私有依赖环境、本地可信代码和合规权重。laptop.py 懒加载实际入口，仅允许进程看见一张已分配的卡。NF 每次清空内部历史，时间融合由本模块统一管理。Difix 使用本地基模目录、微调权重与本地 Difix3D 代码；此对照不给额外实拍参考，原版有参考照片的路径需另测。文件输出含正常/失败状态、峰值、装载时间与逐帧记录；CPU 模式不会导入 PyTorch。

```bash
python -m cfsd.enhance.laptop --help
# 仅限之后获准的独立笔记本进程
HF_HUB_OFFLINE=1 python -m cfsd.enhance.laptop "$SEQUENCE" "$NEW_NF_RUN" --mode nf --weights "$NF_PT" --size 384x216
HF_HUB_OFFLINE=1 python -m cfsd.enhance.laptop "$SEQUENCE" "$NEW_DIFIX_RUN" --mode difix --weights "$DIFIX_FT_PT" --model "$DIFIX_REF" --difix-src "$DIFIX_SRC" --size 384x216
```

交换时请 D 明示 f_enhancer=off；该字段未提供时输出为 unverified，已启用的 F 增强会被拒绝，避免归因混淆。StreetNVS 和 AnyView-DVS 仅列为后续离线模型对照，当前未接入。原项目、模型、数据和资产许可证见仓库根 LICENSE、NOTICE、LICENSES.md。新增样例全部由 fixture.py 生成。
