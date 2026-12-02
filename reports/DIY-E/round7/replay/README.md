# KITTI 0009 跟车回放时序修复

Agent E · DIY-P0-E-007 · v7.9 追加项 · 审核基线 `77ef8577551aafff98ece7505a8d54e1e36a2731` · 成果分支 `exec/diy-e-viewer`。实现与启动包固定在 `35ee3f3fcda7cd552afad8f63aeaaebaa53a9fb8`。[任务原文](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/e6c28099af9068772e89661caca7f3f83194207d/tasks/TASK.md) · [下载本轮 Windows 启动包](https://raw.githubusercontent.com/tsihaolan-bit/diy-tesla-fsd-reality-view/35ee3f3fcda7cd552afad8f63aeaaebaa53a9fb8/reports/DIY-E/round7/replay/CFSD-KITTI-Replay.zip)

解压后双击 `Open-KITTI.cmd`。默认地图为 F 的 `D:\挑战杯CFSD\f-private\kitti-v77\native`，静态层 SHA-256 为 `e160269e99f67ebf21bfc47ac1c0ad4f5bc355eead17916e4bfe77c2d7753a0e`。训练 0 步，直接读取已有缓存。D 输出的 `site/trained` 也可拖入同一入口。首次构建需要 Git、Python 3、可用的 x64 工具链或私有工具链下载，以及支持原生管线的 NVIDIA 驱动。[F 的场景与运行环境](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/9769dc1ae1ffabd5c80075d0e68ffc107c5e0777/reports/DIY-F/round7/RESULT.md) · [D 的地图修复入口](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/8ec5a9e54c708b253bd750058523729ee4741dc0/reports/DIY-D/round7/film-fix/RESULT.md)

```powershell
# 解压目录内启动；需要看同一机位时点 Pause，再切换 SR Quality。
py -3 -B vk_sr/play.py

# 若几何修复后孔边仍有孤立飞点，可选用静态覆盖率过滤。
py -3 -B vk_sr/play.py --clean-specks
```

**另有同路段实机画面可立即播放。** F 提交 `9769dc1` 的左栏为原图，右栏为天空过滤地图，两边均为 DLSS Quality、同一侧视机位和正常速度。E 从视频直链解码了全部 29 帧，2560×768、30 fps、0.967 秒。视频 SHA-256 为 `404d9c6149d48c52ef540b7105ad92c899a5fedb4fa578ee655bb15da6181283`。E 本次时序补丁的实机前后对照仍待录制。[播放 F 的天空修复对照 MP4](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@9769dc1ae1ffabd5c80075d0e68ffc107c5e0777/reports/DIY-F/round7/media/KITTI-0009-sky-repair-1x.mp4)

### 改动与实测

混合光栅开启有序片元互锁，以同一覆盖表面写入深度和实例 ID。反投影包含本帧亚像素抖动，给 NGX 的向量为输入像素单位的当前到上一帧位移。静态背景用相机位姿投影，已匹配车辆先转入上一时刻的刚体姿态。遇到显露、深度不符、表面变更或出屏，将该像素的 NGX 当前颜色偏置设为 1。换车辆曝光时背景继续累积；切镜、循环、尺寸变化或求值中断时重置。只缓存前一帧的深度和归属，颜色历史由 NGX 管理。[几何逻辑与源码](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/35ee3f3fcda7cd552afad8f63aeaaebaa53a9fb8/cfsd/viewer/native/vk_sr/replay_guides.slang) · [上游与许可](../../../../cfsd/viewer/native/vk_sr/temporal-NOTICE.txt)

| 实际输入 | 执行结果 |
| --- | --- |
| D 固定 `6865c3d`，KITTI 0009 道路实录、41 个曝光、48,000 个静态点 | 原始导出、对应原生包和升级前的 `drive.vkgs` 三个入口逐字节产生相同工程，SHA-256 为 `4c4421c0bf4c75912c3ec96d93f2b26180c172f3a364c131dfcb4153b5acf9dd`。静态 SPZ 保留 `2360010c5c82a209eb8491a51c1ef109c6930ea07378515ceacf4f23a3b4a3b6`。该对照的动态层为空。[D 的固定地图](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/tree/6865c3de31995aa09d79a83853e1160f86147681/reports/DIY-D/round7/geometry-fixed) |
| D 的单曝光 KITTI 当前车辆回归 | 同一静态层与 62 点车辆层同时保留，物体 SPZ 为 `f16d6be47bf1b85fbbd8f2c98932caedaaa5c58edb10da0096c7f9847be3461a`，从点簇估计出 1 个框。新工程 SHA-256 为 `e1634bc87ed2d2e83267582142bf9a8e8e6b280b268ff2b0966404e3ff1606a1`。这一帧只验证载入和估姿。[图层来源](../SIDE_GHOST.md) |
| 51 个 KITTI 真实曝光时间戳配测试位姿，以及 D 的 41 曝光实际工程 | C++ 回放各采样 269 个不等间隔的显示时刻，曝光错选均为 0。51 帧时钟时长 5.17194 秒，暂停、循环和中点 18° 机位通过。 |
| 受控几何与车辆输入 | 将发布包内实际 Slang 函数编译为 CPU 代码，16/16 通过。焦距 32 px、深度 10 m 的静态点，前后相机位移 0.625 m 得到 +2 px；车辆位移 1.25 m 得到 −4 px。另测车辆转 90°、新露背景、不同所有者、出屏、切镜、天空、零覆盖弱边、静态孤点和邻车保护。两个已知运动 SPZ 点簇在平移和旋转后均保留身份，间断及竞争匹配转为新身份。 |
| 原生集成与发布包 | Linux 完整 C++ Release 编译、链接成功。Native 与 SR 的混合光追着色器和有序光栅片元着色器通过 Vulkan 1.3 `spirv-val`。光栅 SPIR-V 含 `PixelInterlockOrderedEXT`，6 个关键 UBO 字段在 C++ 和 SPIR-V 的字节偏移一致。远端 ZIP 的 23 个文件可解压，SHA-256 为 `fc2ce009023826fd8ddefeec26dac7c8278f51d2e4c7d8307c9ac9a44522baf5`，重开使用已准备的场景缓存。 |

在解压目录可复跑模块验收。第三行需要 Linux、Slang 2026.8 和 C++17。

```text
python -B vk_sr/play.py <地图目录或旧版drive.vkgs> --prepare <新的输出目录>
python -B vk_sr/tests/check_tracks.py
python -B vk_sr/tests/check_guides.py --slangc /path/to/slangc
```

### 仍待实机核验

CPU 云端在创建原生 Vulkan 设备时退出，运行命令及原始错误如下。

```text
vk_gaussian_splatting --headless 1 --headlessFrameCount 3 --diyReplay 1 --inputProject drive.vkgs --replaySR 1
Required extension not available: VK_KHR_fragment_shading_rate
Required extension not available: VK_EXT_fragment_shader_interlock
Vulkan error: VK_ERROR_INITIALIZATION_FAILED from createDevice()
```

F 的 51 曝光原图及分割在其私有目录。对于没有标注轨迹的 SPZ，车辆身份和姿态来自点簇估计。云端未测该图上实际关联成功率、SR 残影改善幅度和开启互锁后的帧率。F 可在 5070 Ti 播放同一段 2.033–2.967 秒，分别录下修复前后 1× 跟车画面；检视车尾后方刚露出的路面、车辆轮廓和循环首帧，在 SR active 状态记录帧时。可选覆盖率过滤默认关闭。


# v7.9 初次交付记录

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

顶部的 **SR Quality** 可原位切换显示模式；状态 **SR active** 由 NGX 成功求值驱动。可在切换前点 **Pause** 保留同一时刻。拖动窗口边缘可检查物理像素输出。初次交付的版本在换车辆层时重置整帧历史。
