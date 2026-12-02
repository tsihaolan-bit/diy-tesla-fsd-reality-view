# KITTI 0009 原生跟车回放

[播放正常速度的实机 SR 素材](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@8488f2bd227541be5037e2ae503a64c42fe80ee2/reports/DIY-E/round7/replay/KITTI-SR-1x.mp4) · [下载 MP4](KITTI-SR-1x.mp4)

[下载 Windows 启动包](https://raw.githubusercontent.com/tsihaolan-bit/diy-tesla-fsd-reality-view/9a5eab5cef2deb558a74f8c984ab32b20b013790/reports/DIY-E/round7/replay/CFSD-KITTI-Replay.zip)。解压后双击 `Open-KITTI.cmd`。默认打开 F 已建的 51 组道路场景。系统需要 Git 与 Python 3，首次启动在用户缓存内构建 Viewer。也可把 D 后续导出的场景目录拖到该启动文件上。[运行与构建说明](../../../../cfsd/viewer/native/vk_sr/README.md#v79-连续回放)

片中是 F 在 Windows 5070 Ti 渲染的 KITTI 0009 侧视，原始观测为 2.033–2.967 秒。E 从 F 发布的三路对照取出右栏，把 29 个原有画面按 30 Hz 播放。输出为 1280×720，时长 0.967 秒。此片保留 F 的原机位。新跟车机位需在原生入口运行。[F 的原片](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/90ef890427d2366f98d8a5b47bcc12a159f2c985/reports/DIY-F/round7/media/KITTI-0009-SRQ.mp4) · [F 的 NGX 实测](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/e2513068ded178afecc4e17893fe5f2726df41cf/reports/DIY-F/round7/srq51.json)

数据来自 Geiger 等人的 KITTI Raw，序列为 `2011_09_26_drive_0009_sync`。补色地图使用相机、Velodyne 和 OXTS，训练 0 步。片段沿用源数据的非商业许可。[数据集](https://www.cvlibs.net/datasets/kitti/raw_data.php) · [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/)

## 实测与复跑

E 在 `82e0982` 上接续开发，沿用 F 已验证的 hybrid-3DGS 和 NGX Quality。回放代码与启动包固定在 `9a5eab5cef2deb558a74f8c984ab32b20b013790`。F 的 51 组地图静态层 SHA-256 是 `e160269e99f67ebf21bfc47ac1c0ad4f5bc355eead17916e4bfe77c2d7753a0e`。本包引用 F 本机已有的地图。[v7.9 任务单](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/40ed042dc8dac02ce58a8101d1e84f9101542179/tasks/TASK.md)

- 从发布链接重新下载 ZIP 并解压，准备 D 的 41 曝光 KITTI 导出及 E 对应的原生包，两份 `drive.vkgs` 逐字节相同，SHA-256 均为 `00cbca032281e583c0c63e8233735f6c579fa699dfafc9b1e6c10ea5cc898edb`。单曝光车辆样例同时保留了静态和当前物体两层。[D 的固定输入](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/tree/6865c3de31995aa09d79a83853e1160f86147681/reports/DIY-D/round7/geometry-fixed)
- 将 Viewer 自身的 C++ 时间采样器接到 KITTI 0009 左彩相机的 51 个实际时间戳，时长 5.171943424 秒。用测试位姿和层编号检查了 269 个不等间隔的显示时刻，错选曝光 0 次；暂停、跨尾循环、首尾跟车和中点 18° 侧后方均通过。41 曝光 D 场景在相同采样下也通过。[固定时钟来源](https://github.com/aziz-hamadi/3D-scene-reconstruction-using-camera-Lidar-with-KITTI-dataset/blob/00bc059cab648642c9862d2070f3069460d6c45e/KITTI_SAMPLE/RAW/2011_09_26/2011_09_26_drive_0009_sync/image_02/timestamps.txt)
- Linux 已完成整个 Vulkan Viewer 的编译和链接。云端使用软件 Vulkan 运行 `vk_gaussian_splatting --headless 1 --headlessFrameCount 3 --diyReplay 1 --inputProject drive.vkgs --replaySR 1`，在 `createDevice()` 返回 `VK_ERROR_INITIALIZATION_FAILED`，缺少 `VK_KHR_fragment_shading_rate`、`VK_EXT_fragment_shader_interlock` 等扩展。新跟车视角的实际窗口、换曝光处的车尾拖影仍待 5070 Ti 检查。
- 正常速度片段已从远端下载并解码，视频 SHA-256 为 `fedbcabb9b6153bbdf622f9c34837762fa9aad1f4e9ff3f8d6a36e3496783517`，Windows 启动包 SHA-256 为 `ee5057cbdc63f77429c460423c5c1b26ad5ca4d74e91863d5e5d3077b9a8d23f`。

解压启动包后，也可在该目录的 PowerShell 运行：

```powershell
py -3 -B vk_sr/play.py
```

顶部的 **SR Quality** 可原位切换显示模式；状态 **SR active** 由 NGX 成功求值驱动。可在切换前点 **Pause** 保留同一时刻。拖动窗口边缘可检查物理像素输出。若当前曝光的车辆层换成另一份 SPZ，程序同时更新可见实例并重置时域历史。
