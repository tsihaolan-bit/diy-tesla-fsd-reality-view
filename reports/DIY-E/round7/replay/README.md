# KITTI 0009 原生跟车回放

[播放正常速度的实机 SR 素材](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@8488f2bd227541be5037e2ae503a64c42fe80ee2/reports/DIY-E/round7/replay/KITTI-SR-1x.mp4) · [下载 MP4](KITTI-SR-1x.mp4)

[下载 Windows 启动包](CFSD-KITTI-Replay.zip)。解压后双击 `Open-KITTI.cmd`。默认打开 F 已建的 51 组道路场景。系统需要 Git 与 Python 3，首次启动在用户缓存内构建 Viewer。也可把 D 后续导出的场景目录拖到该启动文件上。[运行与构建说明](../../../../cfsd/viewer/native/vk_sr/README.md#v79-连续回放)

片中是 F 在 Windows 5070 Ti 渲染的 KITTI 0009 侧视，原始观测为 2.033–2.967 秒。E 从 F 发布的三路对照取出右栏，把 29 个原有画面按 30 Hz 播放。输出为 1280×720，时长 0.967 秒。此片保留 F 的原机位。新跟车机位需在原生入口运行。[F 的原片](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/90ef890427d2366f98d8a5b47bcc12a159f2c985/reports/DIY-F/round7/media/KITTI-0009-SRQ.mp4) · [F 的 NGX 实测](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/e2513068ded178afecc4e17893fe5f2726df41cf/reports/DIY-F/round7/srq51.json)

数据来自 Geiger 等人的 KITTI Raw，序列为 `2011_09_26_drive_0009_sync`。补色地图使用相机、Velodyne 和 OXTS，训练 0 步。片段沿用源数据的非商业许可。[数据集](https://www.cvlibs.net/datasets/kitti/raw_data.php) · [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/)
