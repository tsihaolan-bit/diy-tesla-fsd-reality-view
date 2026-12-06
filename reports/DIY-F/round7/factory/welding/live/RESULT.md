# 焊装厂预训练 MVSplat 跟车实测

RTX 5070 Ti Laptop 在收到新观测后，中位 **304 毫秒**能在 Windows 桌面看到更新后的跟车图，P95 为 **323 毫秒**。12 秒仿真轨迹回放中，每秒实际显示 6.94 个不同的跟车画面，环境观测约每秒更新两次。模型直接使用既有 RealEstate10K 权重，焊装厂微调步数为零。

[同机位跟车视频](follow-comparison.mp4) · [沿用上一版右侧镜头的对照视频](side-comparison.mp4) · [跟车原尺寸样图](follow-sample.jpg) · [侧视原尺寸样图](side-sample.jpg)

两段视频左侧都是当时真正送显的 MVSplat 图像，右侧从此前 30,000 步地图按左侧每次送显的相机矩阵和内参离线渲染。输出 640×640，视频按桌面确认时间保持各帧，再封装为 25 FPS，各 291 帧。两边车身使用同一位姿示意图层。重建、渲染与比较均未使用 DLSS 或插帧。

## 速度和画质

| 模式 | 编码与解码中位耗时 | 新包到像素就绪 P50 | 新包到桌面确认 P50 / P95 | 显示不同画面 | 环境更新 |
|---|---:|---:|---:|---:|---:|
| 跟车，前向与下向两组 | 272 ms | 290 ms | 304 / 323 ms | 81 帧，6.94 FPS | 23 次，1.91 Hz |
| 原片右侧镜头，右向一组 | 138 ms | 142 ms | 160 / 173 ms | 116 帧，9.98 FPS | 23 次，1.91 Hz |

另外用最终交付的双击启动器重跑一次跟车。23 次新观测更新的中位数 **328 ms**、P95 **364 ms**，74 个不同画面均通过桌面帧号核对，平均 **6.37 FPS**。两次跟车分别报告以保留本机运行波动。[启动器复测原始记录](follow-repeat-trace.json)

每个方向用该方向最近两次到达的照片和对应位姿，分别预测 131,072 个高斯。跟车组合两组高斯以覆盖车前和近地面，同步执行两次模型前向。新观测到来时耗时较长，116 个可显示车姿中跳过了 35 个较旧的车姿。相机输入频率约 2 Hz，位姿 10 Hz。两模式各回放一次，完整更新均有独立桌面帧号确认；不能从这段短测推断实车时延上限。

墙面、柜体、黄线和前方的车能较快显现。跟车图左侧出现黑洞，柜体边缘起波纹，近处格栅纹理破碎。第 120 帧另有独立的右侧模拟相机原图：模型只收到第 110 和 115 帧的左侧相机组右向图，当前姿态为 120。MVSplat 得到 10.18 dB / SSIM 0.387，完整静态地图得到 19.77 dB / 0.719。后者已使用整段路线的观测。这个较难的侧视样本显示两者的画质差距，跟车虚拟机位没有对应真值照片。

## 延迟怎样测

压缩 PNG 预置在内存中，独立输入线程按原始时间节奏释放包并打接收时间戳。模型在包到达后才解码、用 CUDA 推理和渲染。桌面窗口绘制像素和每帧独有的颜色编码，等待 DWM 合成，再从属于本窗口的桌面位置核对该编码。接收到验证成功之间的时间包括排队、图像解码、模型、读回、界面提交和桌面确认，是软件可测的显示延迟上界。训练地图只在独立的右侧对照与回看中加载。

模型加载与预热不计入表中。从回放第一包开始，跟车首个画面在 790 ms 后可见，其中包含等待第二次曝光。相机曝光、无线传输和屏幕面板发光未测。实际逐帧时钟、输入编号和相机矩阵见 [跟车记录](follow-trace.json)、[侧视记录](side-trace.json) 和 [汇总及 SHA-256](measurements.json)。

## 本机打开和复跑

将本成果分支置于现有 F 工作区的 agent-f 目录下，双击 [Run-Live-Follow.cmd](Run-Live-Follow.cmd) 重新运行跟车模型，或用 [Open-Welding-Map.cmd](Open-Welding-Map.cmd) 独立打开完整静态地图。回看窗口支持拖时间条、空格播放暂停、左键拖动环绕、滚轮缩放、Esc 退出。回看时使用已保存地图的最终状态，可查看历史车姿。本机实际通过启动器重载相同地图并验证了切换时间和拖动后的两个不同视角。地图与上一版 SHA-256 一致。两入口依赖 F 私有环境及文件。

在工作区根目录分别运行下列命令。使用新目录保存当次回放，避免覆盖现有结果。生成报告的目录须与之前的 welding/full、welding/sensor.png 保持同样的相对关系。

```powershell
$py = 'f-private/kitti-v75/env/Scripts/python.exe'
$tool = 'agent-f/cfsd/neural-graphics/welding_mvsplat.py'
& $py -Bu $tool f-private --record follow --out f-private/welding/live-nvs/repeat
& $py -Bu $tool f-private --record side   --out f-private/welding/live-nvs/repeat
& $py -Bu agent-f/cfsd/neural-graphics/welding_live_report.py f-private f-private/welding/live-nvs/repeat agent-f/reports/DIY-F/round7/factory/welding/live-repeat
& $py -Bu $tool f-private --review
```

## 模型与数据

私有工作目录为 `f-private/welding/live-nvs`，上游工程在 `mvsplat`，权重在 `re10k.ckpt`。沿用现有 F 的 CUDA gsplat 扩展、PyTorch 2.12.1+cu130 及驱动 616.64；在该目录的 `deps` 添加 e3nn 0.5.8、omegaconf 2.3.0、antlr4-python3-runtime 4.9.3、opt_einsum 3.4.0 和 opt_einsum_fx 0.1.4。跟车模式 PyTorch 峰值已分配 1.23 GiB。

采用作者的 MVSplat 编码器、GaussianAdapter 与 RealEstate10K 配置，严格加载全部编码器参数，使用原配置 256×256 每输入视角、球谐四阶。显示端接收世界坐标高斯均值、协方差、不透明度和球谐系数，交给已有 CUDA gsplat 渲染。模型没有读取完整静态地图、激光或模拟深度。权重 48,019,233 字节，SHA-256 为 `83d0d9eaa753fa4a1f925288dc1f90b8c3297fad0ab0f6ed1f11a1c5946da25a`，只存于 F 私有目录。模型代码为 MIT，报告不重新发布权重。[固定上游源码](https://github.com/donydchen/mvsplat/tree/01f9a28edb5eb68416e7e63b01f8d90c3bdfbf01) · [权重来源](https://huggingface.co/dylanebert/mvsplat/blob/d7e500cfce8b87c3917497e3f789bf528d03cdc9/re10k.ckpt)

CMU AirLab TartanGround，CarWelding/Data_diff/P1000，CC BY 4.0。彩色图、标定与位姿均来自室内仿真。取帧 90–210，帧 120 的曝光整组留出，回放可用的观测截至各自当前时间。两种模式顺序运行。报告中的右侧视角沿用上轮的 rcam_right 轨迹，独立帧与上次发布的原生渲染逐像素核对（容许最大 1 个灰阶）。[数据源](https://huggingface.co/datasets/theairlabcmu/TartanGround/tree/388faf9c800568cfc6828fa47e063f8369397eb3/CarWelding/Data_diff/P1000) · [输入哈希](../inputs.json) · [3 万步地图记录](../full/RESULT.md)
