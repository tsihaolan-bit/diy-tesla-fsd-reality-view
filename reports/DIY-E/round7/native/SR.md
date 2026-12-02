# F 的 Vulkan Super Resolution 接入

实际目标是 Windows RTX 5070 Ti。F 的已发布环境清单确认当时的 Windows 能枚举 Vulkan，当时的 shell 未发现 CMake、cl 和 VULKAN_SDK。该记录没有确认本轮 5070 Ti 上的可执行文件、驱动版本或 D3D12 场景渲染器。F 的两份现成交付分别提供 NVIDIA Vulkan 样例的启动规划，以及独立 SPZ 解码、深度投影与相机对齐。沿用这个后端可直接消费 E 的 .vkgs。F 可在目标机运行以下只读命令并记录实际路径、哈希和设备。[F 的原生后端调查](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/06aef9770cc106b33885f17afbbfb66363abfe7d/reports/DIY-F/RESULT.md) · [F 的投影和回放工具](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/tree/06aef9770cc106b33885f17afbbfb66363abfe7d/cfsd/neural-graphics/round2)

```powershell
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv
Get-FileHash $Viewer -Algorithm SHA256
Get-Command cmake,cl,vulkaninfo -ErrorAction Continue
```

## 每帧输入

| 数据 | 样例和 E 的接入点 | 目标机须核实 |
|---|---|---|
| 静态和当前车辆 | 两层分别是原文件的内容寻址副本，共用 FLU→Y-up 的 X −90° 实例变换。每个连续帧以对象哈希选层，空值清层。相机眼点、目标、FOV、裁剪面按作者时间线插值。 | 连续测量时保持进程、句柄、静态实例常驻，按 trajectory.json 替换当前层。逐个打开并重建工程只用于核对静帧。 |
| 跟踪车辆与运动 | tracked GLB 需要根据 tracks.json 的车型、尺寸、颜色、轨迹 ID 和前后位姿建立常驻实例。3DGRT 能用当前命中位置、实例局部坐标和 prevTransform 计算过去命中点。 | 单帧对象 SPZ 以世界坐标重新采样，文件或点序不能充当稳定车辆 ID。跟踪不完整处记录范围，另报动态 ROI。当前测量深度包为零对象，62 点夹具仅证明当前层能解码、可见和移除。 |
| 场景颜色 | 用同一 Vulkan 设备的线性 HDR 渲染色，去掉 HUD、曝光后处理和文字。SR 后使用相同色调映射。单独分配目标分辨率的可写输出视图。 | 记录 GPU、格式、用法、可见子资源范围，GPU barrier 保证源写入完成、NGX 输出可供后续采样。E 的接口固定 pre-exposure=1 和自动曝光。 |
| 有效深度 | 3DGRT 命中写 clip.z / clip.w，未命中写远平面，标准深度近 0 远 1。带反向 Z 的其他后端须同步创建标志。沿用同一可见表面和透明度策略。 | 在车边、背景、天空各读回一块，保存命中覆盖和深度值。测距深度图来自 KITTI 原相机，追车视图必须重新生成深度。 |
| 运动矢量 | 算未抖动的上帧像素位置减本帧像素位置。左上像素坐标，低分辨率像素为单位，MVScale=(1,1)。3DGRT shader 有命中、移动实例和天空分支。 | 保存同机位静止、移动相机、移动车三组向量及重投影残差。预生成的 RG 值须验证实际通道和 Y 方向。SDK 的低分输入尺寸用于 NDC→像素转换。 |
| 相机抖动 | trajectory.json 给出 Halton(2,3)，单位为输入像素，按样例 m_currentJitter 的约定注入投影/射线。适配器按样例的 NGX 封装传相反符号。 | 把实际使用的两个数与投影和 API 参数一起记录。静止场景的未抖动 MV 为零。 |
| 历史重置 | 两段的第一帧 reset=true，其余按各自的 previous 索引。 | 首次、切镜、跳播、新图、改变内外分辨率或重新启用时丢弃旧历史。尺寸改变重建 feature。正常运动保持历史，GPU 完成后再释放旧句柄与资源。 |

着色器中这些 guide 的生成受 DLSS 编译宏和管线开关控制。样例的 raster pipeline 0 可直接检查地图和机位。它的默认工程不会为独立 SR 生成整套 guide。最短接线是在带 guide 的 3DGRT 上增加独立 SuperSampling 模式，在该模式下也启用所需导出。三组性能对照全部使用这一相同后端和配置。[Guide 着色器](https://github.com/nvpro-samples/vk_gaussian_splatting/blob/d9253468591e03ede90ee519d81d500f444362ef/shaders/threedgrt_raytrace.rgen.slang#L2159) · [运动向量定义](https://github.com/nvpro-samples/vk_gaussian_splatting/blob/d9253468591e03ede90ee519d81d500f444362ef/shaders/dlss_util.h) · [已发布的 RR 调用](https://github.com/nvpro-samples/vk_gaussian_splatting/blob/d9253468591e03ede90ee519d81d500f444362ef/src/dlss_wrapper.cpp#L368)

## 接入顺序和对照

1. 在 F 独立渲染模块中取得目标 VkDevice、同队列的命令缓冲、已初始化 NGX 的 capability 参数和独立的 feature 参数。调用 E 头文件的 `queryQuality` 查 SuperSampling.Available 和 Quality 最佳输入尺寸，再分配资源。记录返回值与实际内外尺寸。
2. 以 `createQuality` 创建标准 `NVSDK_NGX_Feature_SuperSampling`。每帧透传可用的低分颜色、同像素深度、运动、抖动与 reset，调用 `evaluateQuality`。任一次失败保留原生画面并记录返回码。最终一帧 GPU 完成后调用 `NVSDK_NGX_VULKAN_ReleaseFeature`。头文件已在 CPU 上编译为目标文件，SDK 和驱动均从 F 私有环境取得。[E 的 Vulkan 接口](../../../../cfsd/viewer/native/sr_quality.hpp) · [与样例匹配的 SDK 310.5.0](https://github.com/NVIDIA/DLSS/blob/c653f2eafe2297dece8c8f76af39f73cf39f1bac/include/nvsdk_ngx_helpers_vk.h)
3. 同一张 F 自建地图、同一轨迹和车辆状态运行三次。第一组按目标分辨率原生渲染。第二组按 SDK 查询的输入尺寸渲染并双线性放大。第三组以相同低分输入运行 SR Quality。关掉 RR、帧生成、动态分辨率，锁定与对照无关的采样、光照和曝光。首图截图用 D 的 1280×720，性能测试另选共同输出尺寸并记录实际 viewport。
4. 保存每组的地图/时间线/轨迹 SHA、训练步数、driver/SDK、输入/输出尺寸、同机位无损图和连续段。相同预热后用 GPU timestamps 记录渲染、放大及合计的逐帧时间，报 p50/p95、峰值显存、样本数和切镜首帧。单列车轮廓、背景与空洞。原版 Viewer 自带 ego GLB、地面条、路径和 cutaway，独立工程只含所绑定几何。截图能校准机位。像素/性能的三臂对照须锁住原生后端的图层与合成。

### CPU 复核

在 E 仓库根运行。NV 是 NVIDIA Vulkan 样例固定检出，SDK 是 DLSS SDK 的 include 目录，VK 是 Vulkan-Headers 的 include 目录。标准 SR 文件能用 Vulkan-Headers `d4a196d8c84e032d27f999adcea3075517c1c97f` 构建，无需编译第三方渲染器。E 只向组内目录提交自己的接线代码。

```bash
S="$NV/3rdparty/spz/src/cc"
c++ -std=c++17 -O1 -I"$S" cfsd/viewer/native/probe.cpp "$S/load-spz.cc" "$S/splat-types.cc" -lz -lzstd -pthread -o "${TMPDIR:-/tmp}/diy-spz-probe"
"${TMPDIR:-/tmp}/diy-spz-probe" "$SCENE/static.spz"
c++ -std=c++17 -isystem "$SDK" -isystem "$VK" -include cfsd/viewer/native/sr_quality.hpp -x c++ -fsyntax-only /dev/null
OPENBLAS_NUM_THREADS=1 python -B cfsd/viewer/native/check_motion.py "$PACK"
python -B -m unittest discover -s cfsd/viewer/native -p test_bind.py
```

在真实静态点中心的 1.9667→2.0000 秒两帧上，分别直接投影、从本帧设备深度反投影后再投到前帧。1280×720 的追车、侧视共有视锥点分别为 46,353 和 33,058，中位运动为 1.759 和 6.176 输入像素，最大差小于 10⁻¹² 像素。这里计算的是点中心运动，遮挡、透明度和动态物体需要实际 GPU 的逐像素验证。[逐视角数值](measured/motion.json)
