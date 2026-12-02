# KITTI Raw 0009 本机地图与原生显示

## 正式交付 · 修复训练后画面缺失与严重拖影

在 F 笔记本上可以[直接用浏览器打开正式修复地图](http://127.0.0.1:8765/KITTI-0009-repaired.html)。已在 Codex 浏览器中打开并看到道路、树和 1,135,488 个静态高斯的加载提示。离线入口为本机 `f-private/kitti-v75/site/KITTI-0009-repaired.html`。页面内嵌相同的 SPZ 和浏览器渲染依赖，支持拖动、缩放、全景和俯视。用本机已有的离线地图模板和正式导出重新生成该页面的命令为 `f-private\kitti-v75\env\Scripts\python.exe -B agent-f\cfsd\neural-graphics\kitti0009_repaired_web.py f-private`。

本轮沿用 KITTI Raw 0009 的已建地图、1,500 步 checkpoint、51 次传感器曝光和 151 个原跟车机位。正式输入为 D 的保覆盖导出 `390a80dd8276501da220368207aee081790fa02b` 与 E 的原生时序捕获 `1c59c12abb9a3b3a89f2a5568549f4ceba93f342`。F 在 Windows RTX 5070 Ti Laptop 上编译并运行。成果分支 `exec/diy-f-neural-graphics`，任务提交 `289a9f072e7ce97df898a416cc3c56178fbe01b6`，基线 `06aef9770cc106b33885f17afbbfb66363abfe7d`。

**[播放 0–5 秒正常速度对照，全程左为训练前 sky-fix、右为正式修复](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@e0b039d805d75e2c64904570b510f2e1bff88855/reports/DIY-F/round7/media/KITTI-0009-fixed-follow-1x.mp4)** · [同一修复地图，左原生、右 DLSS SR Quality](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@e0b039d805d75e2c64904570b510f2e1bff88855/reports/DIY-F/round7/media/KITTI-0009-fixed-native-sr-1x.mp4) · [1.833 秒训练前、旧训练、新修复的同机位裁图](media/KITTI-0009-fixed-road.jpg)

**实测通过。** 1.833 秒的前景路面、墙和路边停着的车恢复到训练前的覆盖。以训练前亮像素（RGB 最大分量 >24）为参照，统计同一位置变成近黑（≤8）的像素。该帧的路面区域共 44,200 个亮像素，旧训练版中 44,158 个变黑，修复后为 0；墙面 981 → 0，停放车辆 508 → 0。整段中，75,925,624 个基线亮像素帧在旧训练片中有 48.70% 变黑，正式修复片中仅 5 个变黑。旧训练片来自此前渲染器；三个版本使用相同相机和记录时间。该指标衡量新增黑洞，不能衡量地图在观测范围以外的完整性。

**拖影部分通过。** 渲染了原生全场、原生静态层、原生车辆层、正常 SR 和逐帧清空历史的 SR。两路 SR 的实际光线采样编号和投影抖动在 151 帧上逐帧匹配。用独立跟踪结果选出移动车辆刚离开、本帧原生已显露背景的位置。18 次曝光切换共得到 332 个有效像素；正常与清空历史两路的最大颜色分量差均值 1.92、P95 为 8（满量程 255）。其中 6 个超过 16，分别出现在 0.70、1.30、3.60 秒。差值表明旧帧对输出仍有影响，尚未证明所有车辆的旧轮廓都已消失。

**地图仍有的缺陷。** 0 秒镜头后方有大块空白，3.27 秒右下树叶呈拉长色团，5.00 秒近处两侧仍有拉长纹理。这些位置在训练前、修复后原生和 SR 里均可见，关闭 SR 不能恢复已有地图缺少的细节。默认回放保持训练前 sky-fix，新修复作为可单独打开的地图。

**本机性能。** 两段视频均为每栏 1280×720、30 fps 源时间，全长 151 帧含 5.000 秒端点，使用同一混合光追管线。51 组源曝光中有 49 组落在该时间窗内。NGX 实际执行 SR Quality，未启用插帧。修复图原生 GPU 帧时间均值 / P95 为 8.71 / 16.78 ms，SR 为 28.87 / 49.58 ms。这里测的是整条渲染路径。两段媒体从发布地址回读，SHA256 均与本机一致。[输入输出哈希、逐曝光车辆统计、GPU 日志哈希及像素结果](film-final.json)

本机正式地图为 `f-private/kitti-coverage-d9a109460bc22fe5/scene/static.spz`，8,204,635 字节，SHA256 `5cc7d5d81fdac6edd30aeff3f3b5f05f5ca6ffd0f88693a2d6eb6765659c6565`。使用自由查看入口实际生成的同一份静态工程进行了原生绘制测试，输出 1280×720，PNG SHA256 `ab63b23f1d7d3472b2302345af56947e486e6de2327a13eb2313136708995c24`。未测试人工鼠标漫游的响应时间。

**地图如何恢复。** 原地图有 1,135,488 个高斯。旧训练用权重最高的 120,000 个作为起点，checkpoint 中 81,259 个通过透明度门槛，训练导出进一步裁到 75,427 个。新导出恢复全部 1,135,488 个，保留位置、透明度、尺度、朝向，使用 checkpoint 和多次观测为其中 3,412 个点修正颜色。新增训练步数为 0。D 单独修复 51 份车辆图层，其中 49 份使用跟踪结果。E 采集时逐曝光切换车辆；D 的导出时间线未附带轨迹文件，E 按车辆点集估算运动。用于评估车尾的移动区域取自独立跟踪器。

**在本机打开。** 双击 [修复后的静态地图](../../../cfsd/neural-graphics/Open-KITTI-repaired-static.cmd) 可以自由转动相机。该入口加载正式导出的 `scene/static.spz`，默认原生光追。要看跟车，运行下方第一行，追加 `native` 可关闭 SR。无参数的跟车入口沿用训练前 sky-fix 基线。

```powershell
.\agent-f\cfsd\neural-graphics\Open-KITTI-coverage-replay.cmd repair
.\agent-f\cfsd\neural-graphics\Open-KITTI-coverage-replay.cmd repair native
```

**复跑。** 从本机工作区根目录执行。已完成的候选和录制目录受覆盖保护。首次复跑需在新私有输出目录使用同一份原始缓存。下面 `film-repair/D2`、`film-repair/E2` 分别保存上述 D、E 固定 SHA 的 `cfsd/geometry/kitti51` 与 `cfsd/viewer/native`，不修改其源码。F 在拷贝出的 E 查看器上将基准测试的光线随机采样编号绑定到录像帧号，日常交互仍使用原有时钟。首次不固定时，两次录制的抖动相同，151 帧的光线采样编号都有偏移，故该次数据不能用于历史误差统计。

```powershell
$p=(Resolve-Path f-private/kitti-v75/env/Scripts/python.exe).Path
$w=(Resolve-Path f-private/kitti-v77).Path
$src=(Resolve-Path agent-f/cfsd/neural-graphics).Path
$d="$w/film-repair/D2/cfsd/geometry/kitti51"
$e="$w/film-repair/E2/cfsd/viewer/native/vk_sr"
$t="$w/film-temporal"
$map="$w/../kitti-coverage-d9a109460bc22fe5"
& $p -B "$d/coverage_export.py" f-private
& "$src/kitti0009_build_film.ps1" f-private -Capture
$exe="$t/renderer/_bin/Release/vk_gaussian_splatting.exe"
& $p -B "$e/play.py" "$map/scene" --prepare "$t/drive-new"
& $p -B "$e/play.py" "$w/sky-fix/scene" --prepare "$w/film-repair/drive-base"
& $p -B "$e/capture/f_capture.py" "$w/sky-fix/native" "$t/baseline-aligned" $exe --count 151 --start 0 --view tesla --mode srq --pipeline 3 --reference "$w/sky-fix/follow-all/frames.json"
& $p -B "$e/capture/trained.py" --follow --coverage $map --viewer $exe --out "$t/candidate-aligned"
# 车尾评估复用 tracker 轨迹，缺少该缓存时先生成。
if (!(Test-Path "$w/film-repair/tracks/tracks.json")) {
    & $p -B "$w/../kitti-v75/diy/tools/track_objects.py" "$w/sky-fix/bundle" --out "$w/film-repair/tracks"
}
& $p -B "$src/kitti0009_finish_capture.py" $w $map agent-f/reports/DIY-F/round7
```

来源为 Geiger 等人的 KITTI Raw `2011_09_26_drive_0009_sync` 城市道路。左右彩色相机提供颜色，黑白双目辅助深度，Velodyne 提供实测距离，OXTS 提供车辆位姿。成片按 CC BY-NC-SA 3.0 分享。未使用室内或合成数据。原始传感器数据、checkpoint、SDK 和 Viewer 二进制保存在本机。[KITTI 来源及许可](https://www.cvlibs.net/datasets/kitti/raw_data.php)

## 先行适配记录 · D、E 正式修复到达前的独立版本

**[播放 0–5 秒修复对照：左为训练前 sky-fix，右为新修复](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@159f58963e054951b85577bed91fafd2f9e8a718/reports/DIY-F/round7/media/KITTI-0009-coverage-repair-1x.mp4)** · [同一新地图，左原生、右 SR Quality](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@159f58963e054951b85577bed91fafd2f9e8a718/reports/DIY-F/round7/media/KITTI-0009-coverage-native-sr-1x.mp4) · [1.83 秒训练前、旧训练、新修复三图](media/KITTI-0009-coverage-1p833.jpg)

训练后大片变黑的前景路面已经恢复。1.83 秒时，镜头左侧的墙、前方道路和右侧停着的车都保留到修复图里。新图与训练前的可用基线接近。0 秒时车后方仍缺大范围观测，3.27 秒时右下角仍有模糊团块，5 秒时两侧仍有拉长纹理。原生画面里也能看到。修复版作为独立候选，回放和原生展示的默认入口采用训练前 sky-fix。旧训练地图可显式选取。

### 实机链路与覆盖

F 在 Windows RTX 5070 Ti Laptop 上直接读取原 1,500 步 checkpoint，未重新训练。以 1,135,488 个 sky-fix 高斯作为永久地图，复用 D 的 `Observations.evidence`、`clean` 和 SPZ 导出。只移除重复观测中有车辆证据、同时缺乏静态支持的 247 个点，保留 1,135,241 个。checkpoint 给有观测支持、与训练表面距离小于 6 cm 的 12,920 个点提供了受限的颜色调整。D 此固定提交的原版入口会选择旧基线或稀疏训练图，本轮由 F 的适配器选择密集底图、加载 checkpoint，并调用 D 的几何与车辆实现。

车辆静态层与每次曝光的车辆层分开。D 的跟踪器在 51 组曝光中得到 2 个停放轨迹和 5 个移动车辆轨迹。49 组曝光实际使用了 D 的跟踪融合。融合后的车辆点还要在该次曝光保留的车辆表面 12 cm 内。E 的 Vulkan 指引按车辆身份、前后深度及相机运动处理历史。录制时仅改变播放时钟和相机来源，逐帧使用此前保存的 151 个相机矩阵、曝光索引、1280×720 输出和 30 Hz 时间戳。左右两个 SR 通道均使用 853×480 输入并实际执行 NGX，均有 151 个指引记录。首帧清除历史。无插帧。左侧 E 根据原 sky-fix 分曝光点集估计运动，右侧 E 读取修复导出的轨迹。

| 检查 | 结果 |
|---|---|
| 全段亮区变为近黑 | 以训练前画面 RGB 最大值 >24 的 75,463,083 个像素帧为参照，旧训练片中有 48.407% 变为 ≤8，修复片中有 0.00447%。这是画面覆盖指标。旧训练片采用此前的查看器，同一相机和时刻。 |
| 1.833 秒前景路面 | 参照区域 44,200 个亮像素，旧训练画面中 44,158 个变为近黑，修复版为 0。右墙区域相应为 981 → 0，右侧停放车辆区域为 504 → 0。 |
| 车辆离开后的历史残留 | 同图分别录制“带车／只画静态层”的原生与 SR，共四次。跟踪旧车点须在上一原生画面确实可见，投到本帧后离开当前车辆覆盖区，且本帧原生与静态参照的 RGB 分量差均 ≤4。得到 22 次曝光切换、294 个像素样本。带车 SR 与静态 SR 的最大通道差均值 2.16、P95 为 7（0–255）。3 个样本超过 16，位于 0.90、1.10、1.53 秒。 |
| 实测 GPU 帧时间，均值 / P95 | 基线 SR 24.86 / 34.49 ms；修复 SR 26.34 / 33.43 ms；修复原生 8.82 / 17.89 ms。该轨迹下原生更快。数值覆盖本次整个渲染调用，非独立 NGX 开销。 |

**验收边界。** 已验证路面覆盖恢复、车辆层随真实曝光切换、E 的时序模式和 NGX 实际求值。上述 294 个样本是严格筛选后的可见车尾区域，不能覆盖所有车辆。图层隐藏也会改变深度及历史指引，差值不全部等于肉眼可见的拖影。未取得第三人称真值，尚未证明所有机位的拖尾消失。需要人工复核的时间点已列出。现有完整地图、旧 checkpoint、训练前回放和旧训练版均独立保留。[输入输出 SHA256、逐帧车辆统计、屏幕区域和时序残留记录](film-coverage.json)

### 打开与复跑

在本机工作区根目录运行。直接双击 [回放入口](../../../cfsd/neural-graphics/Open-KITTI-coverage-replay.cmd) 默认打开训练前基线。用以下参数打开修复候选。

```powershell
.\agent-f\cfsd\neural-graphics\Open-KITTI-coverage-replay.cmd repair
.\agent-f\cfsd\neural-graphics\Open-KITTI-coverage-replay.cmd repair native
```

任务分支 `taskF@289a9f072e7ce97df898a416cc3c56178fbe01b6`，开发基线 `06aef9770cc106b33885f17afbbfb66363abfe7d`，前序 F `c35dbffa3a28e55ce5663989fd30a459c32f46ab`。D `3b366c482f4422013038a3a8e1304018b1386806` 和 E `e449c6d4db32e0e44e5fbfc40c0715b44e85ac78` 均以该 SHA 解包到私有目录。B 的 51 组 KITTI Raw 0009 输入、标定、位姿和许可见下方原记录。本轮只使用本机的数据、既有私有工具链和 SDK。D 使用的 Open Reality View 代码遵循其附带的 PolyForm Noncommercial 1.0.0 及署名；E 的实现随包包含独立的时序署名和许可。未随仓库分发 SDK、checkpoint 或原始道路数据。

以下为本轮新私有输出目录首次构建顺序，已完成的输出可直接打开。录制目录已存在时脚本拒绝覆盖。

```powershell
$private=(Resolve-Path f-private).Path
$w="$private/kitti-v77/film-repair"
$old="$private/kitti-v75"
$p="$old/env/Scripts/python.exe"
$src=(Resolve-Path agent-f/cfsd/neural-graphics).Path
$e="$w/E/cfsd/viewer/native/vk_sr"
# D、E 子目录分别解包上述固定提交的 cfsd/geometry/kitti51 和 cfsd/viewer/native。
& $p -B "$old/diy/tools/track_objects.py" "$w/../sky-fix/bundle" --out "$w/tracks"
& $p -B "$src/kitti0009_film_repair.py" $private
& "$src/kitti0009_build_film.ps1" $private
& $p -B "$e/play.py" "$w/../sky-fix/scene" --prepare "$w/drive-base"
& $p -B "$e/play.py" "$w/scene" --prepare "$w/drive-new"
& $p -B "$src/kitti0009_drive_capture.py" $w base srq
& $p -B "$src/kitti0009_drive_capture.py" $w new srq
& $p -B "$src/kitti0009_drive_capture.py" $w new native
& $p -B "$src/kitti0009_drive_capture.py" $w new native --static-only
& $p -B "$src/kitti0009_drive_capture.py" $w new srq --static-only
& $p -B "$src/kitti0009_vacated_pixels.py" $w
& $p -B "$src/kitti0009_screen_coverage.py" $w
& $p -B "$src/kitti0009_normal_speed_pair.py" $w "$w/comparison.mp4"
& $p -B "$src/kitti0009_normal_speed_pair.py" $w "$w/native-sr.mp4" --toggle
```

## 训练后地图与全光追测试

**实测通过：同一张训练后地图可以同时开启全光追 3DGRT 和 DLSS Super Resolution Quality。** 在 2.5 秒树冠放大图上，右边的颗粒比左边少，树梢上几处偏青白的斑块仍然可见。两侧黑色是查看器的空背景。现有结果可以支持显示更平滑，树木和天空的完整分离仍未达到。

| 实机结果 | 固定版本直链 |
|---|---|
| 同一地图、同一时间，左全光追，右全光追加 SR Quality | [正常速度播放](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@df14038a00d0fde28298b6eddbe4d2a4e8f07ad7/reports/DIY-F/round7/media/KITTI-0009-trained-RTX-SRQ-1x.mp4) · [2.5 秒树冠放大图](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@df14038a00d0fde28298b6eddbe4d2a4e8f07ad7/reports/DIY-F/round7/media/KITTI-0009-trained-RTX-SRQ-trees.png) |
| 同为混合渲染加 SR，左旧地图，右修复并训练后的地图 | [同机位正常速度播放](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@df14038a00d0fde28298b6eddbe4d2a4e8f07ad7/reports/DIY-F/round7/media/KITTI-0009-trained-repair-1x.mp4) · [上轮半速原片](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@90ef890427d2366f98d8a5b47bcc12a159f2c985/reports/DIY-F/round7/media/KITTI-0009-SRQ.mp4) |
| 训练后的全段跟车至侧后，混合渲染加 SR | [151 帧，30 fps，1 倍速](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@df14038a00d0fde28298b6eddbe4d2a4e8f07ad7/reports/DIY-F/round7/media/KITTI-0009-trained-follow-1x.mp4) |

全光追开关实验的两次着色器日志均有 `PIPELINE = 2` 与 TLAS 构建记录；SR 开启一侧还记录了 NGX SuperSampling Quality 实际评估成功。原生分辨率为 1280×720，SR 从 853×480 输出到同样的 1280×720。两边地图 SHA256 均为 `0960a41601da9fd303cb08f496950ce1b7ba08caf74ff793b558d8a07c534ed5`。相同 29 帧的原生 / SR GPU 时间平均为 3.20 / 2.21 ms，P95 为 4.59 / 3.92 ms。另一路录制与这次采样有重叠，这些数字仅描述本次运行。对照未叠加 Ray Reconstruction。

对 2.5 秒的树冠裁切图，在原生图中取与顶部背景相连的暗像素（RGB 最大值 ≤8），只保留距亮像素（最大值 >32）4 像素以内的部分。8,115 个这样的边缘像素中，1,414 个在 SR 输出中超过亮度门限。这个计数描述两种渲染输出的边缘变化，既包含随机光追采样差异，也包含时序重建；没有将其作为树叶分割准确率。

在同一台 RTX 5070 Ti Laptop 上，F 以过滤天空后的融合地图为起点，调用 D 的训练、断点保存和导出逻辑。92 张照片用于优化，10 张照片留作原相机位评估。1,500 步和原版评估共用 299 秒，Difix 轮数为 0。训练输出 81,259 个可见高斯，原版导出器剔除过大的高斯以及落在自车行驶空间内的高斯后，最终静态地图含 75,427 个高斯，SPZ 为 896,538 字节。原来的 51 帧照片和 51 帧动态车流均按时间保留。E 的回放入口已绑定训练地图；录制沿用 E 的相机轨迹和曝光索引，由 F 的 Vulkan 查看器逐帧抓取。

相机位评估在有初始覆盖的静态区域计算，PSNR 从 13.20 dB 升至 17.57 dB。融合起点使用了全部 51 次采集，10 张照片只从本轮外观优化中留出。对旧片数据时间 2.5 秒的侧视，远处红车仍可辨认，近处仍有浮团和拉长的斑块。路面局部经运动补偿的 28 对帧，旧图与训练图共同有效的像素对为 1,468,624，亮度残差均值从 15.64 降到 10.59，P95 从 91 降到 30。侧视机位没有对应真实相机，树枝轮廓和车尾拖影的绝对误差未测。[训练、地图与 checkpoint 哈希](kitti-trained.json)

本机静态地图位于 `f-private/kitti-v77/sky-fix/optimization/site/trained/static.spz`，checkpoint 位于 `f-private/kitti-v77/sky-fix/optimization/checkpoint.pt`。本机重开命令如下。树冠对照使用全光追 3DGRT（pipeline 2）。跟车录像使用混合 3DGS+3DGRT（pipeline 3），切换模式时均保留同一地图。没有开启帧生成。

```powershell
.\agent-f\cfsd\neural-graphics\Open-KITTI-0009-fixed.cmd --stage trained --time 2.5 --pipeline rt --mode sr
.\agent-f\cfsd\neural-graphics\Open-KITTI-0009-fixed.cmd --stage trained --time 2.5 --pipeline rt --mode native
```

本机复跑采用下一节所列的 `$w`、`$old`、`$src`、`$p`、`$exe`、`$e` 和 `$ff`。原任务依赖在 F 私有目录，未安装全局 SDK。CUDA 13.2 编译 GPU 目标，使用现有私有 MSVC、与 PyTorch 2.12.1+cu130 对应的头文件和导入库，链接 gsplat 1.5.3 的 CPython 3.13 扩展。D 的补丁与源文件在临时目录内统一为 LF。导出复用了已缓存于 `kitti-v75/site/assets` 的查看器资产。

```powershell
$fix="$w/sky-fix"
$env:KITTI_GSPLAT_EXTENSION="$w/torch-ext/link-private/gsplat_cuda.pyd"
& $p -B "$src/kitti0009_train_repair.py" (Resolve-Path f-private)
& $p -B "$e/bind.py" "$fix/optimization/site/trained" "$fix/native-trained-rerun" --stage trained
& $p -B "$e/vk_sr/play.py" "$fix/optimization/site/trained" --prepare "$fix/drive-trained-rerun"
& $p -B "$src/kitti0009_srq.py" "$fix/native-trained-rerun" "$fix/rt-rerun" $exe --pipeline 2 --count 45 --reference "$w/compare51/frames.json" --mode native --mode srq
& $p -B "$src/kitti0009_repair_film.py" "$fix/rt-rerun" "$fix/rt-rerun" "$fix/media-rerun" $ff --matching-window "$w/compare51/summary.json" --slug KITTI-0009-trained-RTX-SRQ --tree-crop
& $p -B "$src/kitti0009_tree_edge.py" "$fix/rt-rerun" "$fix/media-rerun/tree-edge.json"
& $p -B "$src/kitti0009_srq.py" "$fix/native-trained-rerun" "$fix/follow-trained-rerun" $exe --start 0 --count 151 --view follow-rear --mode srq
```

## 追加修复：KITTI 0009 天空融色与正常速度回放

旧片数据时间 2.5 秒，画面中央的大块白色遮住了远处的树和街边车辆。修正版在融合前分离天空，用双目、相邻曝光和激光约束保留的深度。相同机位上现在可以看到后方红车和建筑边缘。近处仍有成团的深色高斯，部分车身边缘也仍然发虚。

| 实机视频 | 打开后看到的内容 |
|---|---|
| [修复前后并排，1 倍速](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@9769dc1ae1ffabd5c80075d0e68ffc107c5e0777/reports/DIY-F/round7/media/KITTI-0009-sky-repair-1x.mp4) · [2.5 秒原尺寸截图](media/KITTI-0009-sky-repair-2p5.jpg) | 左旧右新，同为 DLSS Quality。逐帧锁定旧片的相机、曝光序号和数据时间，2.033–2.967 秒，29 帧。 |
| [修正版跟车至侧后，1 倍速](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@32babf564e6ededcee58f937fdbe7e747a438aa7/reports/DIY-F/round7/media/KITTI-0009-sky-follow-1x.mp4) | 从数据时间 0 至 5 秒，151 帧，跟随 E 的车姿，前三秒平滑转至 18° 侧后方。 |
| [修正版关闭和开启 DLSS](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@32babf564e6ededcee58f937fdbe7e747a438aa7/reports/DIY-F/round7/media/KITTI-0009-sky-sr-toggle-1x.mp4) | 左原生 1280×720，右 SR Quality 853×480 → 1280×720，地图、车流、相机和时间相同。 |
| [上轮三路原片，半速](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@90ef890427d2366f98d8a5b47bcc12a159f2c985/reports/DIY-F/round7/media/KITTI-0009-SRQ.mp4) | 旧图的原生、双线性和 SR Quality。请按画面标示的数据时刻对齐。 |

这些视频使用融合地图，优化步数为 0。新视频以 30 fps 播放实际渲染的相机轨迹采样，车辆观测约 9.67 Hz。未启用帧生成。场景来自 Geiger 等人的 KITTI Raw 2011_09_26_drive_0009_sync，按 CC BY-NC-SA 3.0 分享衍生画面。左、右彩色相机提供颜色，黑白双目辅助深度，Velodyne 提供实测距离，车辆位姿来自 OXTS。该组均为真实道路数据。[数据来源和许可](https://www.cvlibs.net/datasets/kitti/raw_data.php)

### 5070 Ti Laptop 实测

| 测量 | 原图 | 修正版 |
|---|---:|---:|
| 静态高斯数 | 1,480,766 | 1,135,488 |
| 双彩色相机 102 次曝光中，投到语义天空且落在 1–35 m 的点中心像素数 | 1,802,355 | 157,835 |
| 其余像素中投到 1–35 m 的像素数 | 17,276,211 | 15,850,998 |
| 路面固定区域运动补偿后相邻帧亮度差，平均 / P95（0–255） | 16.25 / 91 | 10.22 / 39 |

天空区域共 4,490,345 个像素。两张静态地图用同一组天空掩膜和标定回投。过滤后天空近景投影减少 91.2%，其余区域也损失了部分覆盖；未观测的方向保留空白。路面取原片共同的 28 对相邻帧，在区域 x=[100,620)、y=[510,625) 内对两组均通过前后向光流检查的 1,658,524 个像素对计算。这个数字衡量局部亮度稳定性。侧视真值、车尾拖影的独立定量测量、自由视角几何精度仍未取得。

修正版相同的 29 帧中，原生 GPU 帧时间平均 19.30 ms（P50 19.13、P95 23.97），SR Quality 平均 12.82 ms（P50 12.92、P95 15.60）。NGX 日志记录了 SuperSampling Quality 创建成功和实际执行成功。此为两次短程实机采样，后台 CPU 构建及笔记本功耗未锁定。全跟车片的 SR GPU 时间平均 9.97 ms。黑色区域和近处团块在 SR 开关两侧仍可见。[输入、输出、视频哈希与测量](kitti-repair.json)

### 本机打开与复跑

双击 [Open-KITTI-0009-fixed.cmd](../../../cfsd/neural-graphics/Open-KITTI-0009-fixed.cmd) 在原数据时间 2.5 秒的位置打开修正地图，可用查看器相机自由探索。传入 `--mode native` 可关闭 SR。首次原版 GPU 融合从日志时间 14:14:12 至 14:14:36，约 24 秒，另用 19.8 秒导出；不含前置天空分割。地图位于 `f-private/kitti-v77/sky-fix/scene/static.spz`。静态地图与 51 次曝光的动态层分别保存。历史地图仍可独立打开。

以下 PowerShell 命令在 F 工作区根目录执行。使用一个新输出目录重跑过滤、原版融合和回放，可保留现有版本。

```powershell
$old=(Resolve-Path f-private/kitti-v75).Path
$w=(Resolve-Path f-private/kitti-v77).Path
$src=(Resolve-Path agent-f/cfsd/neural-graphics).Path
$p="$old/env/Scripts/python.exe"
$fix="$w/sky-fix-rerun"
$e="$w/E/cfsd/viewer/native"
$exe="$old/sr-work/_bin/Release/vk_gaussian_splatting.exe"
$env:HF_HOME="$old/hf"; $env:HF_HUB_OFFLINE='1'; $env:YOLO_CONFIG_DIR="$old/yolocfg"
& $p -B "$src/kitti0009_sky_filter.py" $w "$old/diy" $fix
& $p -B "$old/diy/run.py" rig --rig "$w/rig" --model S --depth-w 768 --max-depth 35 --device cuda --fuse-device cuda --memory fuse --voxel 0.08 --segment 1 --seg-model "$old/yolo11x-seg.pt" --static points --live none --views none --cache "$fix/cache" --bundle "$fix/bundle" --out "$fix/out"
& $p -B "$old/diy/tools/export_web3d.py" "$fix/bundle" "$fix/scene"
& $p -B "$e/bind.py" "$fix/scene" "$fix/native" --stage untrained
& $p -B "$e/vk_sr/play.py" "$fix/scene" --prepare "$fix/drive"
& $p -B "$src/kitti0009_srq.py" "$fix/native" "$fix/side" $exe --count 45 --reference "$w/compare51/frames.json" --mode native --mode srq
& $p -B "$src/kitti0009_srq.py" "$fix/native" "$fix/follow" $exe --start 0 --count 151 --view follow-rear --mode srq
& $p -B "$src/kitti0009_projection_audit.py" $w "$w/open-rv" $fix
$ff="$w/encoding/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe"
& $p -B "$src/kitti0009_repair_film.py" "$w/compare51" "$fix/side" "$fix/media" $ff
& $p -B "$src/kitti0009_repair_film.py" "$fix/side" "$fix/side" "$fix/media" $ff --matching-window "$w/compare51/summary.json"
& $ff -framerate 30 -i "$fix/follow/srq/f%03d_main.png" -frames:v 151 -c:v libx264 -crf 17 -pix_fmt yuv420p -movflags +faststart "$fix/media/follow.mp4"
```

任务 `8b2f6bad2c6a6a740ca0791e8c00992372c3639a`，基线 `06aef9770cc106b33885f17afbbfb66363abfe7d`。实机输入来自 B `03164241e4050752f6aeb2712d595f750f1a6a5f`，E 原版回放、轨迹和场景绑定来自 `59030a322d48d2f2740fb458f00932419aac2e54`，D 的训练入口固定于 `1d9455a666cd8f69afa806aedda0dd48d6716611`。审计直接调用 Nicolai Nielsen 等维护的 Open Reality View 的 `change_detect.py::map_depth`，固定版本 `cc9fc1d8308c6a20b905f36d86b42f77a170573f`，本地未经修改，适用 PolyForm Noncommercial 1.0.0。[上游代码与署名](https://github.com/niconielsen32/open-reality-view/tree/cc9fc1d8308c6a20b905f36d86b42f77a170573f) · [许可](https://github.com/niconielsen32/open-reality-view/blob/cc9fc1d8308c6a20b905f36d86b42f77a170573f/LICENSE)

## 上轮成果与原始记录

**[播放已展示的三路实机视频](https://cdn.jsdelivr.net/gh/tsihaolan-bit/diy-tesla-fsd-reality-view@90ef890427d2366f98d8a5b47bcc12a159f2c985/reports/DIY-F/round7/media/KITTI-0009-SRQ.mp4)** · [打开同机位原图](media/compare.png) · [从 GitHub 下载原视频](https://raw.githubusercontent.com/tsihaolan-bit/diy-tesla-fsd-reality-view/90ef890427d2366f98d8a5b47bcc12a159f2c985/reports/DIY-F/round7/media/KITTI-0009-SRQ.mp4)

从左到右为原生、双线性放大、独立 DLSS Super Resolution Quality。每路输出 1280×720，后两路输入 853×480；并排视频含标签为 3840×768，15 fps 半速播放，地图训练 0 步。两份媒体与此前本机展示的 SHA256 一致。源数据为 Geiger 等人的 KITTI Raw 2011_09_26_drive_0009_sync，衍生画面按 [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/) 分享。[KITTI 来源与署名](https://www.cvlibs.net/datasets/kitti/)

## v7.7 · 51 组探索记录与可回溯静态地图

任务 `DIY-P0-F-007`，任务提交 `0f2c7f4ff8a4aa9292a2fc5f970d7dd8ca330baa`，开发基线 `06aef9770cc106b33885f17afbbfb66363abfe7d`。**实测通过**。51 组原始观测生成 1,480,766 个静态彩色融合点，原版分割、融合和 SPZ 导出合计 20.14 秒（不含数据预处理）。梯度训练 0 步。51 个时刻的物体层另存。地图可在传感器停止后重新打开、平移、绕看和自由移动。保留早期 41 组归档。

[打开 51 组归档](http://127.0.0.1:8765/archive51/?survey=dfa709bcb24de78fee12fa6ca0758ed785d7769a8cd816d70c4a37c1d002336a) · [各版本点数、SHA、截止时刻](archive51.json) · [41 组旧归档](http://127.0.0.1:8765/archive/)

这是 KITTI Raw 公路实录 `2011_09_26_drive_0009_sync`。左右彩色相机提供表面颜色，黑白双目补充深度，Velodyne 提供实测距离，OXTS 插值提供各传感器曝光位姿。B 的固定代码 `03164241e4050752f6aeb2712d595f750f1a6a5f` 在本机生成 51 组输入。镜像提交 `00bc059cab648642c9862d2070f3069460d6c45e`。KITTI CC BY-NC-SA 3.0，原始媒体留本地。[KITTI 数据集](https://www.cvlibs.net/datasets/kitti/raw_data.php) · [输入适配器](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/03164241e4050752f6aeb2712d595f750f1a6a5f/cfsd/sensors/kitti_multisensor.py)

七个历史截面分别使用前 8、16、24、32、40、48、51 次扫描，最后一份保留 148,293 个反复测得的激光体素。入图要求至少三次扫描命中同一 16 cm 体素，首末间隔至少四个扫描索引；排除彩色相机识别的车辆等动态掩膜，视野外使用激光反射强度。停留物体可能残留，遮挡后方保留空缺。完整图另外使用原版融合器的双目稠密表面，两个版本的点数口径分别记录。归档用内容 SHA 命名；页面的分享链接绑定归档和地图两个 SHA。浏览器禁用外网请求后实测能打开、切换历史、俯视、平移并重开原历史版本。

| 文件 | SHA256 |
|---|---|
| B 输入包的 SHA256SUMS | `edc38b6344077ef18a380a1291c022a8baa9a667b8bd5b7e7ac06b35aa1866ae` |
| 原版导出 static.spz | `e160269e99f67ebf21bfc47ac1c0ad4f5bc355eead17916e4bfe77c2d7753a0e` |
| 原版 timeline.json | `9324fbb1a3dd75f7fb9061d59564f678f93d9ec0fde92dfa858c49856fbf48a8` |
| E 原生渲染交付生成的 replay.json | `a6a4c4b12a9bf89a5bd6df27151e13953fbe6abbd09cfdfda9f30c7ec0ec342c` |

从项目根运行以下 PowerShell。复建时为 `$W` 选择新目录，并将上述 B 提交的 `cfsd/sensors` 准备在 `$W/b/cfsd/sensors`。私有模型和 Python 沿用上一轮。站点使用早期归档中离线保存的 Three.js 和 Spark 文件。

```powershell
$Old = (Resolve-Path 'f-private/kitti-v75').Path
$W = (Resolve-Path 'f-private/kitti-v77').Path
$F = (Resolve-Path 'agent-f/cfsd/neural-graphics').Path
$P = "$Old/env/Scripts/python.exe"
& $P -B "$F/kitti0009_all.py" $Old $W
Copy-Item "$W/rig/cache" "$W/cache" -Recurse
Push-Location $W
& $P -B "$Old/diy/run.py" rig --rig rig --model S --depth-w 768 --max-depth 35 --device cuda --fuse-device cuda --memory fuse --voxel 0.08 --segment 1 --seg-model "$Old/yolo11x-seg.pt" --static points --live none --views none --cache cache --bundle bundle --out out
& $P -B "$Old/diy/tools/export_web3d.py" bundle site/color
& $P -B "$F/kitti0009_archive.py" $W --diy "$Old/diy"
& $P -B "$F/archive_vendor.py" "$W/site/archive/vendor"
& $P -B "$Old/E/bind.py" site/color native --stage untrained
Pop-Location
```

单独重开此归档：`& $P -m http.server 8767 --bind 127.0.0.1 --directory "$W/site"`，然后访问 [独立归档入口](http://127.0.0.1:8767/archive/)。本轮室内和合成场景未测。

## v7.7 · 独立 DLSS Super Resolution Quality

**实测通过**。51 组新版公路地图已进入本机 Vulkan 管线。NGX 打印 `Created NGX SuperSampling Quality 853x480 -> 1280x720` 和 `NGX SuperSampling Quality evaluation succeeded (reset=1)`。侧视同机位原生和 SR 输出均为 1280×720，保存的 SR 输入、深度和运动缓冲为 853×480。首次静态地图结果见 F 提交 `9a86e44`。地图与物体绑定复用 E `a65f32eced306e61dcff30820d2a21ce9776e7b8` 的 bind.py 和 trajectory.py。此次 F 本机编译并运行独立 SR；此前的 RR 记录保留在下文。

从 NVIDIA `d9253468591e03ede90ee519d81d500f444362ef` 及其 `nvpro_core2` 子模块 `eb7c2f25859b0ff279e3bbd8376a8418528da556` 构建。DLSS SDK 为 310.5.0，`c653f2eafe2297dece8c8f76af39f73cf39f1bac`。Vulkan SDK 1.4.363.1、Slang 2026.8、MSVC 14.44.35207、Windows SDK 10.0.26100、NVIDIA 驱动 616.64。MSVC 和两个 SDK 均私有解包。采用源代码补丁和子进程环境设置。原版 Demo、系统级工具链、驱动保持原状。SDK、输入照片和场景均留本机。[渲染器补丁](../../../cfsd/neural-graphics/vk-dlss-sr-quality.patch) · [离线查看器依赖与校验值](../../../cfsd/neural-graphics/archive_vendor.json)

上游的 Apache-2.0 代码修改涉及 DLSS wrapper/denoiser、gaussian_splatting 的参数和 GPU 计时、以及 vrdx CMake 相对路径。国内 Windows 中文目录遇到 Slang 输出文件路径错误，修复为相对路径。MSVC 链接响应文件采用带 BOM 的 UTF-16LE，修复链接器对绝对路径的解码错误。上游第三方各自的许可证仍适用。NGX DLL 沿用 NVIDIA 官方 Windows 样例运行时；独立 SR 选择 SuperSampling 和 MaxQuality，记录创建及首次评估返回值。

复跑时先在隔离的上游源码检出应用补丁，配置 CMake 的 `-DUSE_DLSS=ON -DDISABLE_DEFAULT_SCENE=ON -DCMAKE_BUILD_TYPE=Release`。若工具链是私有解包版，为子进程提供 `INCLUDE`、`LIB`、`PATH`、`VULKAN_SDK` 和 `-DDLSS_ROOT_OVERRIDE=<NGX SDK>`。中文路径可指定 `-DCMAKE_CXX_LINKER_LAUNCHER=<python>;<msvc_link_unicode.py>`。编译目标 `vk_gaussian_splatting`。本机已有成品：

```powershell
$Exe = "$Old/sr-work/_bin/Release/vk_gaussian_splatting.exe"
& $P -B "$F/kitti0009_srq.py" "$W/native" "$W/replay-new" $Exe --count 45
$Encoder = (Get-ChildItem "$W/encoding" -Recurse -Filter 'ffmpeg*.exe')[0].FullName
& $P -B "$F/kitti0009_compare.py" "$W/replay-new" $Encoder
```

单独漫游静态地图时，将 [原生静态地图工程](kitti-0009-static-srq.vkgs) 放入 E 生成的 native 目录，旁边保留 assets 文件夹。本机已经放好。工程只引用哈希为 `e160269e…753a0e` 的永久地图，预置全景、俯视、侧面三个相机，采用独立 SR Quality。浏览器入口负责历史版本回溯，原生 Vulkan 入口负责 SR 显示。

该单层工程另行完成一次本机 headless Vulkan 验证，NGX 创建、评估均成功，输出可见的 1280×720 地图全景。桌面窗口中的手动交互未单测，自由移动已在地图库浏览器中实际操作。[全景与运行记录哈希](static-srq51.json)

```powershell
Push-Location $W
& $Exe --size 1280 720 --inputProject native/kitti-0009-static-srq.vkgs
Pop-Location
```

### 实际运动画面和 GPU 帧时间

在同一张 51 组地图、相同侧视相机轨迹和相同物体层上跑了三次 Vulkan hybrid-3dgs（pipeline 3）。固定 1280×720 输出，逐次渲染 45 帧；静态实例常驻，按传感器曝光切换对应动态实例。两条低分辨率分支共享相同的输入尺寸、相机和曝光，普通放大使用 Vulkan 的线性过滤，SR 分支实际调用 NGX。线性分支使用同一套 guide 的生成路径，因此下表不能直接分离出两种放大算法本身的耗时。

| 实测模式 | 渲染 → 输出 | GPU 均值 | P50 | P95 |
|---|---|---:|---:|---:|
| 原生 | 1280×720 → 1280×720 | 22.10 ms | 21.87 ms | 26.56 ms |
| 普通双线性 | 853×480 → 1280×720 | 15.02 ms | 14.86 ms | 18.01 ms |
| DLSS SR Quality | 853×480 → 1280×720 | 13.52 ms | 13.06 ms | 17.58 ms |

统计和并排视频都取 2.033–2.967 秒，同组 29 帧。首测以 `--load-frames 2` 启动，项目的物体文件仍在异步装载，因此舍弃前 16 帧，覆盖最后一次资产加载及随后的历史预热；默认复跑命令增加了初始加载帧数。三种模式均用 Vulkan 时间戳包围 onRender，从渲染开始至色调映射、辅助图层等本帧 GPU 工作结束。截图读回和视频编码在区间之外。本次是单轮、固定顺序、笔记本动态功耗，未测独立放大器耗时、显示 FPS、峰值显存和操作到显示的延迟。轨迹采样为 30 Hz，物体曝光约 10 Hz，视频用 15 fps 半速呈现。H.264 已解码验证，3840×768、29 帧、1.93 秒。

**画质观察**。同镜头可见路侧树、部分路面和车辆颜色，侧视近景有明显白色块状表面和空洞，三路都存在。普通放大和 SR 的细节有差别，当前区间无法可靠辨认连续标线或分离车尾与背景，故标线闪烁改善和车尾拖影改善均未能判定。动态物体是逐曝光重采样的 SPZ，缺少跨曝光的车体表面对应。没有这个侧视机位的实拍真值。帧生成与多帧生成未测。

本机 `f-private/kitti-v77/compare51` 保存三路原始 PNG、compare.cfg、renderer.log、逐帧时间、并排视频和完整截图。视频 `KITTI-0009-SRQ.mp4` 为 2,393,163 字节；SHA256 `9232e8a0c89cab3b35c9de8c238bcb5ece3076b5ecd858b383516c2cc6d3826e`。静态地图库的全景、俯视和全周激光图保存在私有工作目录下的 dense-wide.png、dense-top.png、lidar-wide.png。[输入输出哈希与汇总](srq51.json) · [每帧 PNG 哈希与 GPU 时间](srq51-frames.json)

## v7.6 · 41 组原始实验

Agent F，DIY-P0-F-007 v7.6。Windows RTX 5070 Ti Laptop 已用原版 DIY 建出可打开的道路地图。首图用 41 张 CAM02 彩色照片。随后按负责人要求加入 CAM03 彩色、CAM00/01 黑白、Velodyne 和 OXTS，并用两台彩色相机恢复表面颜色。当前地图训练步数为 **0**。深度推理、动态分割、建图、车辆轨迹处理与画面渲染均有本地实物。高斯梯度训练在首次光栅化时中断。

## 打开本机地图

私有工作目录为 `D:\挑战杯CFSD\f-private\kitti-v75`。服务从此目录的 site 启动。完整回放需要静态 SPZ、时间线及其引用的物体与照片。

```powershell
Set-Location 'D:\挑战杯CFSD\f-private\kitti-v75'
& env\Scripts\python.exe -m http.server 8765 --bind 127.0.0.1 --directory site
```

[左相机首图](http://127.0.0.1:8765/viewer3d.html?d=fusion&t=2&view=side&play=0&dpr=1&car=0) · [四台相机](http://127.0.0.1:8765/viewer3d.html?d=four-locked&t=2&view=side&play=0&dpr=1&car=0) · [全传感器](http://127.0.0.1:8765/viewer3d.html?d=surround-locked&t=2&view=side&play=0&dpr=1&car=0) · [全传感器原片补色](http://127.0.0.1:8765/viewer3d.html?d=color-locked&t=2&view=side&play=0&dpr=1&car=0) · [车辆处理版](http://127.0.0.1:8765/viewer3d.html?d=traffic-locked&t=2&view=side&play=0&dpr=1&car=0)

切换跟随相机使用 `view=tesla`。原版 Viewer 的 Chrome WebGL2 实测为 ANGLE D3D11，1280×720、DPR 1、暂停在第 2.000 秒。用于图像对比的时间、车辆姿态和相机参考地面高度固定为同一左相机时间线。可看本地 `side-comparison.jpg` 和 `colour-before-after.jpg`。实际点表示车辆和环境，自车显示用原版简化模型。前视小窗保留真实照片。

| 私有目录 | 静态高斯 | 实际来源 |
|---|---:|---|
| site/fusion | 606,217 | 左彩色相机、OXTS、Depth Pro 2-L、YOLO |
| site/four | 1,308,391 | 四台已标定相机各 41 张，均实际推理深度和掩码 |
| site/lidar | 1,280,488 | 四相机深度图在有实测支持的位置使用 Velodyne 光轴距离 |
| site/surround-locked | 1,340,856 | 另加入相机视场外重复观测到的 60,368 个雷达体素 |
| site/color-locked | 1,340,856 | 用 82 张左右彩照重新采样静态与逐帧物体颜色，静态坐标、权重和尺度逐元素相等 |

首图深度 6.38 秒，掩码 1.9 秒，动态像素占 14.2%。原配方在两项完成后因预览器依赖 nvdiffrast 缺失退出。复用这次刚生成的缓存，把无窗口预览设为 points/none，保留 YOLO 物体分离和 fuse 建图。三次进程墙钟合计 25.30 秒（19.45 + 4.32 + 1.53），不含依赖下载及操作间隔。41 个输入时刻各有物体层。四相机冷缓存融合至 SPZ 为 59.73 秒。激光替换后复用缓存融合至 SPZ 为 8.37 秒；两数均含进程和导出，不是 GPU 帧时间。

雷达距相机 1–35 m 的最近回波写入对应像素。四路共替换 2,473,007 个相机像素观测，同一雷达点可出现在多个相机。视场外扩展使用单扫一个样本、16 cm 体素、至少三次返回、跨至少四个样本序号的条件。未逐点运动补偿。补色按标定和位姿将点投进彩色原片，检查光轴深度、动静掩码及遮挡一致性。1,269,164 个静态点和 738,901 个逐帧物体点取得可用彩色观测。其余保留原值。灰色激光面、遮挡边缘散点和缺面仍可见。

车辆处理在独立副本运行。左相机版检出两辆停放车、一辆移动车，照片核验保留三个候选。全传感器版原版核验日志记录六个待判候选中保留四个，另有按轨迹对齐、重叠移除和残点清理；候选数不等同于真值车辆数。车辆模板版与逐帧点层版分别保存。

## 数据与跨组输入

- 任务提交 `c69f78f10b5c5102c7f72e0d25d81b46e44136df`，F 审核基线 `06aef9770cc106b33885f17afbbfb66363abfe7d`。原版 DIY `f85a15bfb09632c1699358f60fde584cc8795bbe`。复用 run.py、rv、tools/train_gs.py、track_objects.py、verify_tracks.py、clean_rest.py、export_web3d.py、viewer/viewer3d.html 及原版车模。未编辑上游源文件。
- B `51d306c9edbbcd811ca4d123d21ba2d20f81d299`。KITTI Raw 2011_09_26_drive_0009_sync；真实道路，传感器为已校正的彩色／单色相机、Velodyne HDL-64E、OXTS GPS/IMU。随数据标定、原始曝光时间、同号 OXTS 米制位姿。CAM02 的 41 张 PNG 与曝光逐项匹配 D 的 input-fixed.json，CAM03 的 41 张 PNG 匹配 B 的公开逐张哈希。其余 10 个时间编号未入图。加入右图后，这 41 张右图不再是独立评测。无室内或合成数据。[KITTI 许可 CC BY-NC-SA 3.0](https://www.cvlibs.net/datasets/kitti/) · [固定镜像](https://github.com/aziz-hamadi/3D-scene-reconstruction-using-camera-Lidar-with-KITTI-dataset/tree/00bc059cab648642c9862d2070f3069460d6c45e/KITTI_SAMPLE/RAW/2011_09_26)
- D 早期位姿/像素交接 `94a4f88c50db2202fc04ac2d46a81b2b41d08d98`，原版配方交接 `6865c3de31995aa09d79a83853e1160f86147681`。本机 B observed 索引为 `6addcfa3525d6cde18751b484e65eb2c5007480d45d8cc8cfc64519985857c2d`，与发布的 `d6c06843…` 不同。原版 B 封装器确实拒绝了它。F Windows 适配用同一批原始观测构建整数中心 Rig，rig.json 为 `d247f02c9ad2921fedb9343d521be7f6e52b837f19b9ad324ac8c68d18486b06`。与 D 发布的保留五位小数的 41 个车身矩阵最大元素差 0.000004984，未声称 B 的整个 Linux 包逐字节复现。D 的正式训练配方还要求半整数中心训练 Rig、30,000 步和两轮 Difix。
- E 首次真实 Vulkan 交接 `1ef782815d20add5dc91e8b1990b1c9ffef18c7c`，左图静态 SPZ `76ef12259df15d62a1d57319835706c9e491872f426b2ccfe24eda5be1553fdb`，replay `78fe9a979bd15075440a1206cf3eed18b5d649fa3511ac5967de913b5f44afea`。实际 Vulkan 日志读取 606,217 个静态高斯及当前层。后续 E `a65f32eced306e61dcff30820d2a21ce9776e7b8` 的 bind.py、trajectory.py 生成 82 个曝光工程、2 个插值交接机位及连续轨迹。补色前全传感器 SPZ 为 `8279633aa8cbd62c65560df1bafb286423bf870021538a98f538f27100f37c0f`，补色后为 `aaf7ab49b158102d5b0d98e2f9cdd066d5b982b45c4af420df0f7fd57eab250f`，补色后 replay 为 `16fa10b6033d5d51ae373e36506d7affefd18aa0eda459ffd8eae302bd9c78cc`。

## 本机复跑

在分支根目录运行。W 是新建的私有工作目录。使用完整的本机现有目录时只需运行上方查看命令。全量复跑先将两份固定源码解包至 W/diy 和 W/b，B 需 cfsd/sensors。将 D 的 input-fixed.json、geometry-fixed/timeline.json 依次保存为 W/D-input.json、W/D-timeline.json，B 的 KITTI-HASHES.json 保存为 W/B-hashes.json。源文件来自上节指定提交。W/env 内使用 CUDA PyTorch 2.12.1+cu130、OpenCV、Pillow、NumPy、SciPy、Ultralytics、Apple Depth Pro 2。W/hf 缓存 Apple L、focal 及 NVIDIA SegFormer-B3，W/yolo11x-seg.pt 用 Ultralytics 官方权重；W/site 下复制原版 viewer3d.html 和 assets。代码沿用原上游和模型各自许可，仓库只提交 F 适配器与报告。

```powershell
$W = 'D:\挑战杯CFSD\f-private\kitti-v75'
$F = (Resolve-Path 'cfsd/neural-graphics').Path
$P = "$W\env\Scripts\python.exe"
$env:OPENBLAS_NUM_THREADS = '1'
& $P -B "$F/kitti0009_observed.py" $W
& $P -B "$F/kitti0009_windows_rig.py" $W
& "$F/kitti0009_first.ps1" -Work $W -Mode bundle
& $P -B "$W/diy/tools/export_web3d.py" "$W/bundle" "$W/site/fusion"
& $P -B "$F/kitti0009_sensors.py" $W stereo
& $P -B "$F/kitti0009_sensors.py" $W four
& "$F/kitti0009_fuse.ps1" -Work $W -Mode four
& $P -B "$F/kitti0009_sensors.py" $W lidar
& "$F/kitti0009_fuse.ps1" -Work $W -Mode lidar
& $P -B "$F/kitti0009_surround.py" $W
& $P -B "$W/diy/tools/export_web3d.py" "$W/bundle-surround" "$W/site/surround"
& $P -B "$F/kitti0009_color.py" $W
& $P -B "$W/diy/tools/export_web3d.py" "$W/bundle-color" "$W/site/color"
& $P -B "$F/kitti0009_lock_views.py" "$W/site" four surround color
```

## 验收缺口

**训练实测失败。** 原版 train_gs.py 加载了 41 张照片并完成分割（29 秒）。本机限定 1,500 步、120,000 点、0 轮 Difix 的独立试跑在第一次 gsplat CUDA 光栅化前退出，累计完成的优化步数为 0。PyPI gsplat 1.5.3 缺少匹配本机的预编译 csrc，JIT 尝试中出现 PyTorch 私有接口签名差异，最终 `where cl` 返回 1。未安装系统级 C++ Build Tools。D 的正式两轮配方另需 NVIDIA difix_ref 核心权重 5,164,040,420 字节及作者约 1.7 GB 权重，加上已使用的模型超过本轮 8 GB 下载额度。[gsplat 官方 Windows 构建说明](https://github.com/nerfstudio-project/gsplat/blob/main/docs/INSTALL_WIN.md)

**原生渲染已出图。** NVIDIA 官方 Windows 包 vkgs-2026.2.12 的 ZIP SHA-256 为 `8f2c145bd26879ef3c8648e63d5cd57166aff88a83d936dfaab9ecb46eccac8c`。全传感器补色前地图的同机位有 1920×1080 光栅原生、1280×720 光栅输入双线性放大、1280×720 混合渲染 RR 开关图。E 工程包含静态层和当前物体层；原版网页的自车、轨迹带和背景合成不在该工程中。GPU 时间 P50/P95、动态层跨帧运动和车尾拖影尚无可引用结果。

**独立 DLSS SR Quality 尚未实测通过。** 现有可执行程序公开的是 DLSS Denoiser 开关；源码复用 NGX 的 DLSSD 创建/评估入口。单独的 SR 需要相应的 NGX 创建/评估、匹配的颜色/深度/运动矢量与曝光、抖动、切镜重置，以及连续帧动态物体的历史对应。已完成的开关图不充当独立 SR 画质或速度结论。帧生成未测。[NVIDIA 样例](https://github.com/nvpro-samples/vk_gaussian_splatting) · [NVIDIA DLSS SDK](https://github.com/NVIDIA/DLSS)

## 补色地图的 DLSS 实测

**光线重建开关已在补色后的自建地图上跑通。** 同一 Vulkan 进程、同一混合渲染管线、同一 SPZ、同一个 2.000 秒插值侧视机位，关闭和打开 RR 均得到可见画面。两图输出均为 1280×720；启用后导出的颜色、反照率、深度、法线和运动矢量缓冲均为 853×480。日志记录 `DLSS_ENABLED = 1` 和图像写出。首次切换未触发管线重建，开启后主图全黑；按样例加入 `--updateData` 后解决。仅设置开关和载入 DLL 均不足以单独说明画面成功。

本机私有目录 `rr-color-final` 保存完整 compare.cfg、renderer.log、off_main.png、on_main.png、on_dlss_*.png 以及 RR-compare.jpg。两张最终图 RGB8 平均绝对差为 0.498/255。该数描述两个输出之差，不能代表准确率。该机位的近处缺面在两侧均可见。此次静态暂停曝光没有车辆运动历史，无法判断车尾拖影、标线闪烁、交互延迟或性能收益。GPU 总帧时间 P50/P95、建图显存峰值未测。首次多进程分档探测在 70 秒启动限时中断；本节数据来自随后成功的单进程对照。

```powershell
$exe = (Get-ChildItem "$W/vk" -Recurse -Filter vk_gaussian_splatting.exe | Select-Object -First 1).FullName
& $P -B "$W/E/bind.py" "$W/site/color-locked" "$W/native-color-new" --stage untrained
& $P -B "$F/kitti0009_rr.py" "$W/rr-new" $exe "$W/native-color-new/handoff-side.vkgs"
```

[场景与查看器截图哈希](artifacts.json) · [开关图、引导缓冲哈希与实际尺寸](rr-color.json)

**独立 SR 已实现接入补丁，尚未编译验证。** F 的实验补丁用于 NVIDIA 样例 `d9253468591e03ede90ee519d81d500f444362ef` 的单独源码副本，原发布程序继续提供 RR。补丁改变 NGX 功能发现、最优输入尺寸、创建和评估入口，选择 SuperSampling MaxQuality、自动曝光、原版 NDC 深度和低分辨率运动矢量，传入抖动与历史重置，并在 SDK 创建和首次评估成功时打印证据。补丁已在干净源码上通过 `git apply --check` 并实际应用至私有副本。私有 CMake 4.5.1 + Ninja 的配置阶段返回 `No CMAKE_C_COMPILER could be found` 和 `No CMAKE_CXX_COMPILER could be found`。当前未生成 SR 可执行文件。还需在兼容 Windows C++/Vulkan 构建环境编译并验证同图运行、透明高斯动态运动矢量及 GPU 时间戳。上游的发布版不是应用补丁后的二进制。[SR 接入补丁](../../../cfsd/neural-graphics/vk-dlss-sr-quality.patch)
