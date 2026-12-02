# F 的原生 Viewer

在 E 成果检出根目录打开 PowerShell。入口默认打开 F 已建的 `D:\挑战杯CFSD\f-private\kitti-v75\site\color-locked`。也可在命令尾传另一个原版导出目录、已有 .vkgs 工程或独立 .spz。

```powershell
py -3 -B cfsd/viewer/native/vk_sr/run.py --mode sr
```

首次运行会在 `%LOCALAPPDATA%\CFSD\vk-sr` 单独检出 NVIDIA 样例 `d9253468591e03ede90ee519d81d500f444362ef` 及其固定子模块，应用增量，构建 Release，再打开窗口。构建机需要 Git、CMake、Visual Studio 2022 的 x64 C++ 工具链及 Vulkan 1.4 SDK。用开发者命令行或私有工具链时也支持已载入环境的 cl 和 Ninja。复用同一构建时只启动应用。首次构建无需显卡，可在另一台有工具链的 Windows x64 电脑完成。

顶部 **DLSS SR Quality** 可随时切回 Native，再切回 SR。两次使用同一进程、同一地图和当前相机。默认冻结在 2 秒，原始导出目录的当前对象层随静态 SPZ 一起加载。可拖动相机，用相机预设切换跟车和侧视。SDK 求值成功后状态显示 `DLSS SR Quality | active`。查询或创建失败时使用原生绘制，求值失败的当前帧显示普通放大，下一帧恢复原生绘制。日志保留 NGX 返回码。41 帧版本的 color-locked 由 F 在 Windows 上建图，1,340,856 个静态高斯，训练 0 步。[F 的地图与源哈希](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/47a72fb7e28d866978a01b27f4ff012b969f609b/reports/DIY-F/round7/artifacts.json)

以原生模式打开同一场景可将 `--mode sr` 改为 `--mode native`。已有本增量生成的可执行文件时，可直接传 `--viewer 'C:\path\vk_gaussian_splatting.exe'`。此路径绕过本机编译。随可执行文件须保留 NVIDIA 构建安装包的 shaders、nvshaders、Slang 和 NGX 动态库。直接用 `cmake --install <build目录> --config Release --prefix <私有打包目录>` 打包。此前发行版的开关是 RR，启动器会检测到其缺少本应用的参数。

云端已将完整 Linux Viewer 与官方 NGX SDK 310.5.0 编译链接。实际 Windows SR 状态由 F 本机每帧的 `NGX_VULKAN_EVALUATE_DLSS_EXT` 返回值驱动。云端软件 Vulkan 驱动缺少该 Viewer 要求的扩展，未执行 RTX 帧。
