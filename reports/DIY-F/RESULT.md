# DIY-P0-F-001 · Agent F 初始化与 CPU 验收

2026-12-01，v1.0，提交 MAINLINE 审核。

| 负责人关心的问题 | 本轮答案 |
|---|---|
| 今天在解决什么 | DIY 生成的三维点交给第二个程序时，颜色、位置和方向能否保留。 |
| 做出了什么 | 4 个带颜色的轴标记、两种格式的独立 CPU 读回检查、限时单卡对照脚本和记录表。 |
| 对项目有什么用 | D 可用同一组轴标记定位导出差异。A、E 可以继续使用原版浏览器。 |
| 画面到了哪一步 | 本轮验证到文件读回。原版 DIY 有合成街道、静态图、动态对象和跟车视角，本轮没有生成新的 GPU 画面。 |
| DLSS 有价值吗 | 固定源码已有光线重建及随之进行的分辨率重建。它是否改善本项目的重影、细节或帧时间仍待对照。 |
| 笔记本表现如何 | 已向负责人本地报告设备枚举结果。Viewer 启动、帧率、功耗和动态画质尚未实测。 |
| 什么还没解决 | Viewer 内显示轴向、D 的交付物、A 的轨迹、E 的视角、动态历史失效、独立 SR/DLAA。 |
| 下一步做什么 | MAINLINE 排期后先开官方 ZIP，看清四个点和相机朝向，再比较同一相机、同一输出尺寸的 3DGRT 原生与 RR。 |

## 任务与状态

| 项目 | 记录 |
|---|---|
| 发布 | `taskF@1a17b9805c41a6d72c6593902de4084628de38c1`，TASK blob `3348a16e601816cd9ff05587c455ed01ea0372f3`，HISTORY 为首版 |
| 领取、开工 | 已领取 v1.0，已独立稀疏检出。专属成果分支原先不存在。按负责人本地执行安排做只读枚举和 CPU 工作，按任务单保留 GPU 排期。 |
| 基线 | `f85a15bfb09632c1699358f60fde584cc8795bbe` |
| 实现成果提交 | `bb569ed283bb795ebb33dcc5ae296adaf1e29b81`，其直接父提交为基线 |
| 交付 | `exec/diy-f-neural-graphics`。第二个提交仅新增本报告；审阅对象为含本报告的分支头，取得最终 SHA 的命令见下。 |
| 审核 | 待 MAINLINE；尚未合并。 |

| 验收项 | 状态 | 证据与范围 |
|---|---|---|
| 小型 SPZ v2 | PASS · CPU 实测 | 原版 DIY 编码，另一个项目 Niantic WASM 解码。位置、包围盒、每个点的轴标记、颜色、三个尺度、旋转、透明度通过。 |
| INRIA PLY | PASS · CPU 实测 | 二进制小端 float，经 plyfile 解析并按 Viewer 源码的基变换复核。未执行 Viewer 原生加载器。 |
| 来源、字段与时钟 | PASS · 设计交付 | 下列交接约定仅用于独立查看器/离线帧。四点为人工生成，采集时间与真实传感器频率不适用。 |
| 构建预检 | PASS · 已检查；构建未做 | Windows 能枚举 Vulkan；当前 shell 查不到 CMake、MSVC cl、VULKAN_SDK，常用 SDK 位置未检出。运行时与编译套件分别核查。 |
| 特性及模板 | PASS · 源码审查与 CPU 命令生成 | 原生/RR 配对生成，独立 SR/DLAA 明确跳过；GPU 命令未执行。 |
| A/D/E 真数据与整机 Viewer | 未做 | 核查远端时仅有 main、taskA–F；没有可领取的成果分支。 |
| 实机 GPU、截图、真实视角误差 | 未做 | 正式单预留后续单卡实验。没有 FPS、显示截图、PSNR、SSIM 或 LPIPS 数据。 |

## 文件与空间检查

测试点对应灰色偏移原点及红 X、绿 Y、蓝 Z，XYZ 以米为单位。使用负坐标、非对称正轴长度、彩色 DC、各向异性尺度、非恒等四元数与不同透明度。CPU 对每个点按原版 Morton 顺序比较；亚毫米量化不会掩盖符号翻转。

| CPU 原始输出摘要 | SPZ v2 | INRIA PLY |
|---|---:|---:|
| 点数 | 4 | 4 |
| 包围盒最小 XYZ，m | −0.2109375, −0.123046875, −0.017578125 | −0.2110000, −0.1230000, −0.0170000 |
| 包围盒最大 XYZ，m | 1.251953125, 2.501953125, 3.751953125 | 1.25100005, 2.50099993, 3.75099993 |
| 最大单轴位置误差，m | 0.000953125 | 7.247925e−8 |
| 最大 RGB8 通道级差 | 1 | 0 |
| 最大自然对数尺度误差 | 0.02955439 | 9.106928e−8 |
| 最大旋转角误差，度 | 0.7783304 | 0（本次计算精度） |
| 最大透明度绝对误差 | 0.001960779 | 2.622605e−8 |
| 文件字节数 | 97 | 581 |
| SHA256 | `0eb281c3be146dd22ebdb46cf46a7708a5709e4b473a4a44eafb006c4c063219` | `5dac274af13cbaff442cf62641ea3209aa575631f157b36a737e5c2514bbda86` |

原始终端末行：

```text
PASS four paired markers; directional SH, device import and displayed axes untested
PREPARED; no process launched
SKIP dlaa: no independent feature entry point at the pinned revision
SKIP sr: no independent feature entry point at the pinned revision
PASS matched paired inputs f7f3c050864d2349c67766a5ade11f960cbbdaaeb4d0ebdd6ef648277be66542
```

**给 D。** DIY `tools/export_web3d.py::encode_spz` 写 gzip legacy v2、SH0、int24 定点（本例 9 位小数）、8 位 alpha/DC/log-scale，以及正 w 约定的 xyz 三分量。训练图可携带每点的三轴尺度、wxyz 和 alpha。Viewer `src/ply_loader_async.cpp::innerLoad` 请求 Niantic 将 SPZ 解到 RUB，内部把 xyzw 调为 wxyz。PLY 按 INRIA 读 x/y/z、f_dc_0..2、opacity logit、scale_0..2 自然对数、rot_0..3 wxyz，随后 RDF→RUB，位置翻转 Y/Z。其高阶读取按整组 f_rest_0..44；本例仅核查 SH0。简单 XYZ/RGB 点云缺少高斯参数。

DIY 文件保留原始世界数值，车体局部前/左/上为 +X/+Y/+Z，浏览器父节点把世界点映射成 (x,z,−y)。Viewer 把 SPZ 当 RUB 解码，不会读取浏览器父节点。为使本例两种文件的**导入后数值**相同，PLY 写入 (x,−y,−z)，wxyz 写入 (w,x,−y,−z)，读回后反变换。相机和车辆须跟随同一世界变换；真实数据是否需要相同处理取决于 D 的文件约定。本例相机明确设置 +Z 为上，无需改变 SPZ。真实接入还要对照可见轴、尺度和重投影，避免重复旋转。原版时间线中的 T_we 是车到世界的 4×4 行序矩阵；相机外参还需叠加车体到相机标定。Viewer 的 INRIA 相机导入读取 fx/fy 和宽高，但此版创建预设时只赋眼点、朝向和上方向，不能据此认定光学内参已还原。

**给 E/C。** 首轮以独立查看器打开场景；离线图通过旁路记录关联 scene_id、snapshot_id、source_frame_id、camera_sha256、采集时钟域和最后观测时刻。原始 timeline.t 的单位保持相对秒；精确纳秒使用十进制字符串，时钟映射单独保存，完成时钟和完成时间另列。CSV 导入时须将纳秒列设为文本。原始观察帧、基础重建帧、图形增强帧、AI 修复/补全帧分别标来源；历史/当前确认另列。将原始观察与基础重建保留为可切回的参考。第一轮固定输入，分别选原生、仅 RR 或后续仅 C 增强；异步关键帧保留自己的观测时刻。新增像素不更新最后确认时刻，不参与避障或危险源判定。

## 固定版 Viewer 与 DLSS

任务指向 [NVIDIA 样例 d925346](https://github.com/nvpro-samples/vk_gaussian_splatting/tree/d9253468591e03ede90ee519d81d500f444362ef)。VERSION 为 2026.2.12。[同名发布页](https://github.com/nvpro-samples/vk_gaussian_splatting/releases/tag/2026.2.12) 的 Windows x64 ZIP 为 63,644,853 字节，SHA256 为 `8f2c145bd26879ef3c8648e63d5cd57166aff88a83d936dfaab9ecb46eccac8c`。Release 标签指向 `d2f603251b1b007c94ee07dd9c5579b7492af6fe`。在 src、shaders、CMakeLists.txt 和对照脚本范围，标签到任务 SHA 的差异是 `shaders/threedgrt_raytrace.rgen.slang`。记录二进制来源时须用标签 SHA。已核实发行元数据；未下载、未解包、未确认 DLL 组合或运行时授权。

| 路径 | 固定源码与输入 | 本轮判定 |
|---|---|---|
| 原生 raster / RT / hybrid | 可选 3DGS 顶点/网格、3DGRT、Hybrid 3DGS、3DGUT、Hybrid 3DGUT。原生输出按目标尺寸绘制，颜色/depth 用于合成或遮挡，无外部时序超分输入要求。Mesh 支持 OBJ/glTF；相机可轨道/自由导航。设备须满足管线所用 Vulkan 特性，RT 需要加速结构、光追管线等。 | 源码支持，实际创建管线未验证。 |
| Ray Reconstruction，带重建输出 | RTX + 驱动通过 NGX RR 能力查询，Vulkan、`USE_DLSS=ON`、NGX 310.5.0、运行库。仅 3DGRT、Hybrid 3DGS、Hybrid 3DGUT。低分辨率 HDR 颜色、硬件 NDC 深度、像素空间运动向量、漫反射/镜面反照率、法线+粗糙度，按需镜面命中距离；抖动、视图/投影、重置，输出到目标尺寸。此调用没有显式曝光纹理绑定。 | 上游可直接测试。Min/Optimal/Max 从同一次 MaxQuality 的 NGX 查询选择输入尺寸。实际输入长宽要读图或运行日志。 |
| 独立 Super Resolution | SDK 支持；RTX + 兼容驱动，初始化后查能力。低分色/深度/MV、抖动、历史重置及曝光配置，高分输出。 | 该版没有独立 SR 创建/求值路径。可复用已有输入，仍需接 feature、尺寸/历史管理和暴露开关；工程量未实测。 |
| DLAA | SDK 独立 SR 路径的原生尺寸模式；输入与输出同尺寸，仍需时序数据和有效运动向量。 | 尚需适配验证。RR 的 Max 尺寸不能充当独立 DLAA 对照。 |
| FG / MFG | 本版没有对应的插帧与呈现链路；后续需单独核查支持矩阵、节奏、界面及延迟。 | 需要另行集成，本轮无证据说明对低速观测有收益。 |

依据为 `CMakeLists.txt`、`src/main.cpp`、`src/gaussian_splatting.h/.cpp`、`src/gaussian_splatting_ui.cpp`、`src/dlss_denoiser.cpp`、`src/dlss_wrapper.cpp`、`shaders/dlss_util.h` 与 `shaders/threedgrt_raytrace.rgen.slang`。样例直接调用 Vulkan NGX；[Streamline SR/DLAA 指南](https://github.com/NVIDIAGameWorks/Streamline/blob/625db07d4bca5abc67d781c42af7e7fb0761f1b6/docs/ProgrammingGuideDLSS.md) 供新增独立功能时对照。

运动向量计算上一帧与本帧的屏幕落点差，以输入分辨率换算为像素；可用 mesh 或 splat 集的上一帧实例变换。半透明像素能混合多个距离，提供给 RR 的代表命中与深度可能无法代表整个像素。新出现的点、重新编号的点集、显露的背景和移动的遮挡边缘需要专门看残影。启用 RR 时常规 resetFrameCounter 会直接返回，以保留连续相机运动的历史；首帧/重新启用有 reset 路径。没有证据表明外部 snapshot 替换或视角瞬切已正确传入 reset。排期后用固定平移和一次硬切分别测试，记录切换前后逐帧残留；缺少连续身份时先比较重置历史的结果。

## 复现与首轮单卡设计

以下 PowerShell 命令在固定 DIY 检出根目录执行，使用独立 Python 环境（本次 Python 3.12.14、NumPy 2.3.5、plyfile 1.1.3、Node 24.14.0）。`$work` 指向检出以外的私有目录。此次复用了已有 Python/NumPy，仅额外下载 36 kB 的 plyfile 到私有目录及 798,509 字节的解码模块。未安装 SDK、驱动或系统级依赖。

```powershell
$work = Join-Path (Split-Path (Get-Location)) 'f-private'
New-Item -ItemType Directory -Force $work | Out-Null
Invoke-WebRequest 'https://raw.githubusercontent.com/nianticlabs/spz/d6c6394308a701bf04f02b756c1f964b15b9d673/spz.js' -OutFile "$work/spz.mjs"
python -m pip install --no-deps --target "$work/pydeps" plyfile==1.1.3
$env:PYTHONPATH = "$work/pydeps"
$env:PYTHONDONTWRITEBYTECODE = '1'
python cfsd/neural-graphics/check_fixture.py "$work/fixture" "$work/spz.mjs"
python cfsd/neural-graphics/benchmark.py native "$work/fixture/axes.spz" "$work/fixture/camera.json" "$work/test-native"
python cfsd/neural-graphics/benchmark.py rr "$work/fixture/axes.spz" "$work/fixture/camera.json" "$work/test-rr"
```

最后两条默认只生成配置；每次用新输出目录。后续授权实测时添加 `--viewer <官方exe> --run --gpu <Viewer独显索引>`，1440p 加 `--height 1440`。每臂最多 60 秒，仅终止该次进程及其采样器。先用四点做功能检查，随后更换有许可的代表性场景（原始 SH 阶数须记录，此脚本固定 SH0）。核对图中轴标记与几何、三维模型能否正确遮挡、视角能否移动；四点场景不能用于推断街景帧率。若原生启动失败，先保存日志，再判断是否需要源码构建。上游要求完整子模块、Vulkan 1.4 SDK、CMake ≥3.22、C++20 编译器，`-DDISABLE_DEFAULT_SCENE=ON` 可跳过默认花束下载，`-DUSE_DLSS=OFF` 可隔离 NGX；系统级安装、大型数据和驱动改动须负责人另行决定。

首对固定 SPZ/camera SHA、3DGRT 全 any-hit、同一适配器、原生与 RR 默认 Optimal，输入尺寸单独量取。先装载，再固定镜头（Home 为 0，导入预设为 1）、预热、计时、最后截图；RR 同时导出辅助缓冲。初次应核对所选 GPU、确实执行的 RT 和 DLSS 计时区、输入和输出图尺寸、预设朝向以及非空彩色几何。存在 fallback、NGX 警告、收敛停渲或只有界面帧时该对照无效。头部无显示模式仅测渲染；独立窗口实验才测呈现 FPS 与交互响应。P95 需要逐帧 GPU timestamp，只有平均值时留空；不同层级 timer 不可相加。显存区分 Viewer 分配值、全卡背景和 500 ms 设备采样最大值，后者可能漏掉瞬间峰值。重复至少 3 对并交替顺序，锁定同一电源状态、分辨率、帧轨迹和其他设置。记录表中缺失项填 NA。显示帧率、渲染帧率、增强更新率和传感器频率分别填写；传输延迟单列。静止四点不能验证运动拖影，后续使用 A 的相机轨迹和 D 的场景再做慢移、遮挡、硬切。

## 来源、提交与审查

| 来源 | 版本、许可与复用范围 |
|---|---|
| DIY Reality View | Fork 基线见上，Apache-2.0。实际调用 tools/export_web3d.py，审阅 README、REPRODUCE、LICENSE、NOTICE、LICENSES.md、tests/web3d_synth.py、viewer/viewer3d.html。保持原版 NOTICE。人工合成点不使用 AV2、GLB、权重或图库。 |
| nvpro-samples/vk_gaussian_splatting | 固定 SHA 见上，Apache-2.0。只读加载器、相机、着色器、DLSS、官方 benchmark.py/CFG 和构建说明。nvpro_core2 gitlink 为 eb7c2f25859b0ff279e3bbd8376a8418528da556，随附 SPZ 记为 b39fe5b90083d520ab77a5f9dcbf6e19c861bf05（CMake 有修改）。未分发第三方代码或二进制。 |
| Niantic spz | MIT，独立 CPU 解码使用官方 gh-pages d6c6394308a701bf04f02b756c1f964b15b9d673 的 spz.js，SHA256 由测试校验。与 Viewer 内嵌 C++ 库的版本和调用环境有别。 |
| NumPy / plyfile | NumPy 2.3.5（BSD-3-Clause 等发行包附带条款）；plyfile 1.1.3（GPL-3.0-or-later）用于独立解析 PLY。本仓仅引用接口。 |
| NVIDIA DLSS / Streamline | 只读 SDK 说明和样例调用；NGX/运行库遵各自 SDK 条款。未下载或重新分发。 |

从基线至交付头完整 diff 仅新增：

```text
cfsd/neural-graphics/benchmark.py
cfsd/neural-graphics/check_fixture.py
cfsd/neural-graphics/read_spz.mjs
cfsd/neural-graphics/record-template.csv
reports/DIY-F/RESULT.md
```

```sh
git rev-parse HEAD
git log --format="%H %s" f85a15bfb09632c1699358f60fde584cc8795bbe..HEAD
git diff --name-status --no-renames f85a15bfb09632c1699358f60fde584cc8795bbe HEAD
git diff --exit-code f85a15bfb09632c1699358f60fde584cc8795bbe HEAD -- . ':(exclude)cfsd/neural-graphics/**' ':(exclude)reports/DIY-F/**'
```
