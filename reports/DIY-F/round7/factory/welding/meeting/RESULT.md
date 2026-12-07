# 焊装厂跟车 · 组会播放版

[近实时跟车纯画面，11.5 秒](welding-live-follow.mp4) · [近实时跟车与两档离线优化，34.5 秒](welding-live-then-refined.mp4)

第一段使用六向 RGB-D + STTN 实验实际送显的全部 107 张原生 640×640 图像，按 Windows 桌面确认时间保持每张画面。实际更新每秒 9.25 次；视频以 30 FPS 封装，重复上一帧直至下次更新。没有添加插帧或平滑处理。在 RTX 5070 Ti Laptop 本地仿真回放里，新观测到显示的中位延迟为 187 ms，P95 为 222 ms。无线传输及冷启动未计入。[原实验](../temporal/RESULT.md)

第二段连续三次播放相同的 11.5 秒路线，每次从相同位置开始。0 秒为在线实测画面，11.5 秒切到训练 6 分 58 秒的 12,000 步静态地图，23 秒切到训练 28 分 43 秒的 30,000 步静态地图。后两段复用同一次既有训练的两个检查点，使用整段采集数据，耗时各自从训练启动计起，另有 7.69 秒前置整图融合。这两段逐帧使用在线记录的相机矩阵、内参及相同的车姿示意图层重新渲染，沿用在线段的播放节奏。可留意蓝色箱柜和墙面边线；前方车辆及近处格栅仍有变形。跟车机位没有对应的真值相机。[训练记录和独立侧视评估](../full/RESULT.md)

数据为 CMU AirLab TartanGround 焊装厂仿真，CC BY 4.0。橙色小车为位姿示意。两段 MP4 均为 H.264、yuv420p，可静音播放。两个视频已完整解码，分别为 345 和 1,035 帧，每帧场景区域与对应未压缩渲染图比较，最低编码 PSNR 分别为 36.71 和 35.51 dB。[数据及版本](https://huggingface.co/datasets/theairlabcmu/TartanGround/tree/388faf9c800568cfc6828fa47e063f8369397eb3/CarWelding/Data_diff/P1000)

在 F 工作区使用已有送显帧和训练缓存复导出：

```powershell
f-private/kitti-v75/env/Scripts/python.exe -Bu agent-f/cfsd/neural-graphics/welding_meeting.py f-private f-private/welding/meeting-repeat
```
