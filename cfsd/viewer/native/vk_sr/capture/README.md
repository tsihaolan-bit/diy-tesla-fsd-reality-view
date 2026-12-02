# KITTI 0009 训练后画面捕获

使用 D 的 2052cb4 或后续保覆盖导出时，传入该次输出目录：

```powershell
.\Capture-Trained-KITTI.cmd --follow --coverage $Coverage --no-diagnostics
```

将 `$Coverage` 设置为含 result.json 和 scene 的目录。程序从 timeline.motionTracks 读取曝光对应的可靠车辆 ID 和姿态，将几何、深度与运动按同一时间绑定。combined/exposures.json 中 boxSource 为 d-motion-tracks，空盒列表表示该曝光没有可靠关联。第一个命令可沿用既有 Windows 编译工具与缓存，会按着色器内容选用新版二进制。

在 F 的 Windows 5070 Ti 上解压 ZIP，在解压根目录运行。复用 F 的私有地图、1,500 步 checkpoint、逐曝光车辆和既有相机缓存。首次启动从固定 NVIDIA 样例编译带捕获修复的 Viewer，使用本机的 Git、Vulkan SDK、已有 E 编译缓存和 F 私有 Python 环境（NumPy、Pillow）。编码复用 F 的 FFmpeg。

```powershell
.\Capture-Trained-KITTI.cmd
```

默认读取 `D:\挑战杯CFSD\f-private`。若位置不同，先设置 `$env:CFSD_F_PRIVATE='实际目录'`。默认跑 F 的侧视全光追管线，先输出同一时刻的原生与 SR Quality 两栏 1× 视频，再跑三个对照。保存位置为 `kitti-v77\sky-fix\E-capture\<本次目录>\combined\trained-native-srq-1x.mp4`。终端打印路径和 SHA-256。每次创建新目录。

```powershell
.\Capture-Trained-KITTI.cmd --follow
.\Capture-Trained-KITTI.cmd --follow --coverage 'D:\挑战杯CFSD\f-private\kitti-coverage-<实际输入指纹>'
```

第一行使用 F 保存的 151 个跟车机位和原训练图。第二行读取 D 修复包已生成的目录，其中应含 `result.json` 和 `scene\`，验证同一 checkpoint、原图与所有渲染资产哈希后按相同机位录制。可先使用 D 提供的导出命令。[D 的固定导出与使用说明](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/390a80dd8276501da220368207aee081790fa02b/reports/DIY-D/round7/coverage/RESULT.md)

`--prepare-only` 可仅生成工程和各路 `compare.cfg`，向 `--viewer` 传入本包此前编译的 EXE 可直接捕获。`--no-diagnostics` 只输出双栏成片。默认另写 `combined/attribution.json`，其中有原生全场、原生静态层、原生当前车辆层、SR 和逐帧清空历史的 SR 原始图片哈希、正投影候选车辆框、曝光、车辆层 SHA、刚体姿态及区域像素统计。对侧视 2.500 s 比较上下两段红色轮廓；对跟车读取路面暗区。投影相交得到候选框，确切归属还需查看静态/车辆单层 PNG。图像和日志位于 `combined/{native,srq}` 及 `controls/{static,current,cold}`。

侧视保持 F 原 45 步、16 步预热、首个可交接电影窗口为步骤 16–44、30 fps、2.033333–2.966667 s。跟车使用原 pipeline 3，侧视使用原 pipeline 2。Windows 具备 NGX/Vulkan 光追能力时才会生成实机成片。

F's capture sequencer is adapted from `cfsd/neural-graphics/kitti0009_srq.py` at `c35dbffa3a28e55ce5663989fd30a459c32f46ab`. The NVIDIA sample is pinned to `d9253468591e03ede90ee519d81d500f444362ef`. See the included project LICENSE, vk_sr/temporal-NOTICE.txt and vk_sr/open-reality-view-LICENSE.txt. NVIDIA NGX retains its SDK terms. KITTI data is licensed CC BY-NC-SA 3.0. The launch archive contains source and launch scripts.
