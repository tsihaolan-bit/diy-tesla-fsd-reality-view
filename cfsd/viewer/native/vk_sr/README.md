# F 在同一张 KITTI 地图上切换 Native / DLSS SR

在 E 成果检出根目录用 PowerShell 运行：

```powershell
py -3 -B cfsd/viewer/native/vk_sr/run.py --mode sr
```

默认打开 F 已建的 `D:\挑战杯CFSD\f-private\kitti-v75\native-color-new\handoff-side.vkgs`，保留 2.000 秒的侧视相机、静态地图和当前物体。地图含 1,340,856 个静态高斯，训练 0 步。若只有原版导出，入口从 `site\color-locked` 读取同一时刻的图层。命令末尾也可指定已有的 .vkgs、地图目录或单个 .spz。双视角交接目录可用 `--view tesla` 打开跟车位。[F 的地图与工程路径](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/4c343124e3cc46dc86cda58e2b3d4a572a5e4207/reports/DIY-F/round7/RESULT.md)

在顶部勾选或取消 **DLSS SR Quality**，窗口保留当前进程、地图和相机。原生和 SR 共用 RTX 高斯管线。实际 NGX 求值成功后显示 `DLSS SR Quality | active`。切镜、换图和改尺寸会重置历史。创建失败时返回原生绘制，求值失败时当前帧普通放大，下一帧恢复原生绘制，日志包含失败阶段和 NGX 返回码。要从原生模式开始，用 `--mode native`。

首次构建需要 x64 Windows、Git、Python 3 和联网。入口在 `%LOCALAPPDATA%\CFSD\vk-sr` 隔离检出 NVIDIA 样例 `d9253468591e03ede90ee519d81d500f444362ef`，应用增量，构建 Release。优先复用现有 x64 C++ 工具链、CMake 和 Ninja。缺少 MSVC 时，脚本在临时目录运行固定版本的下载器，由操作者确认微软许可后，从微软渠道提取编译器和 Windows SDK 到用户缓存。缺少 CMake/Ninja 时通过当前 Python 的 pip 提取对应 wheel。Vulkan 头文件按哈希获取，运行时由驱动提供 Vulkan。已有 NGX 310.5.0 或 Slang 2026.8 SDK 可通过环境变量 `DLSS_ROOT_OVERRIDE`、`Slang_ROOT` 指定其目录。[编译器下载器固定版本](https://github.com/marcotaubmann/portable-msvc/blob/891224822aa102c266e940a31ea194c6b5d62e56/portable-msvc.py)

再次使用同一版本会复用构建。也可用 `--viewer 'C:\path\vk_gaussian_splatting.exe'` 打开另一台 Windows x64 机器打包的本版程序。打包命令为 `cmake --install <build目录> --config Release --prefix <私有打包目录>`，保留随附的着色器和动态库。

云端 Linux 已完成整个 Viewer 的编译和链接。软件 Vulkan 设备在创建阶段缺少原版 Viewer 要求的扩展。Windows 私有工具链下载、5070 Ti 窗口显示及实际 NGX 求值仍待 F 实机验证。

## v7.9 连续回放

从 E 成果仓根目录运行以下命令，或双击上级目录中的 `Open-KITTI.cmd`。默认打开 F 的 `D:\挑战杯CFSD\f-private\kitti-v77\native`，可在命令末尾指定其他 E 原生包或 D 的原版导出目录。

```powershell
py -3 -B cfsd/viewer/native/vk_sr/play.py
```

从 Native 开始播放加 `--mode native`。窗口内 **SR Quality** 开关保留当前时间和机位，成功求值后显示 **SR active**。播放、暂停和重播位于左上角。调整窗口后可看到实际帧缓冲像素尺寸。程序在静态和各物体层全部载入后开始走时，沿跟车位平滑移至 18° 侧后方再返回。输入包使用原始曝光秒数，当前物体取同一时刻最近的曝光。换物体、重播和循环时清除 SR 历史，保持同一物体的连续机位运动保留历史。

首次构建复用上文的私有缓存机制。使用 F 已激活的私有 MSVC、CMake、Slang 和 NGX 环境可节省下载。保留 F 在 5070 Ti 验证过的 hybrid-3DGS 管线、NGX 创建和求值代码及中文路径链接修复。固定 F 补丁 SHA256 为 `2ff793efae0ed18cf64edbe5f271ca0fafd9f8b94a03bf2f837f1c8cef71cc76`。此入口编译专用回放程序，原 v7.8 冻结机位入口继续可用。[F 实测对应的源码](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/e2513068ded178afecc4e17893fe5f2726df41cf/cfsd/neural-graphics/vk-dlss-sr-quality.patch)

准备可移动的场景可运行 `py -3 -B cfsd/viewer/native/vk_sr/play.py <输入目录> --prepare <新目录>`。随后将新目录或其中的 `drive.vkgs` 传给同一入口。准备阶段只需要 Python，自动复制一次静态层及各独立曝光的物体层，原始文件保留在原处。
