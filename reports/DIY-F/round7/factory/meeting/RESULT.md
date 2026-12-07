# 旧厂房跟车和高时延地图回看

[组会短片《小车走过的地方》 · 17 秒](briefing/factory-briefing.mp4) · [投影封面](briefing/factory-cover.jpg)

短片的开场与结尾使用本厂房的 30,000 步静态地图，以新绘制的连续虚拟相机轨迹沿钢轨观察木卷筒。中间两段分别取自已验证的跟车送显帧和延迟实验桌面录屏的地图视口。路线标记来自同段仿真位姿，色点对应最新收到的位置与选中的历史位置。两段在线实验均按原测节奏节选。地图回看和实时跟车分别标明，数据来源为 CMU AirLab TartanGround（CC BY 4.0）。全片 1600×900、H.264、25 FPS，已完整解码 425 帧。复导出命令如下。

```powershell
f-private/kitti-v75/env/Scripts/python.exe -Bu agent-f/cfsd/neural-graphics/factory_meeting_film.py f-private agent-f/reports/DIY-F/round7/factory/meeting f-private/factory/meeting-short
```

旧厂房是有钢轨、木卷筒和高窗的 AbandonedFactory2。Windows RTX 5070 Ti Laptop 重新运行了它的六向 RGB-D + STTN 跟车。实机桌面确认了 109 张画面，29 次新观测首显中位 278 ms、P95 308 ms，每秒显示 7.73 次更新。视频左上是实时运行结果，逐帧数字为“最近一次收到的观测距本帧显示多久”，同一观测可以供多个车姿更新使用。该段本机延迟不含车端通信。

[单画面跟车，14 秒，逐帧标注延迟](factory-live-follow.mp4) · [同路线实时、22 分 03 秒优化、47 分 46 秒优化，42 秒](factory-live-then-refined.mp4) · [画面截图](factory-follow-preview.jpg) · [送显记录](follow-trace.json) · [导出与编码核验](metrics.json)

离线部分重新加载旧厂房自己的 12,000 步、30,000 步地图，两次回放与在线段的相机矩阵、内参、示意小车及画面间隔相同。训练从整段数据备齐后计时，另有约 16.42 秒适配、融合和写图。两条 H.264 MP4 均按帧完整解码，与编码前对应画面逐帧核验。数据及轨迹均为 CMU AirLab 仿真，许可 CC BY 4.0。[旧厂房地图与训练记录](../RESULT.md) · [数据版本](https://huggingface.co/datasets/theairlabcmu/TartanGround/tree/388faf9c800568cfc6828fa47e063f8369397eb3/AbandonedFactory2/Data_diff/P1000)

## 车端数据晚到，接收端能做什么

两端在同一台电脑、本机环回 TCP 上运行。发送端按 2 Hz 取得 29 次六向同步 RGB-D 曝光，包含 34.0–48.0 秒的旧厂房轨迹，逐包发送六相机位姿、内参、采样步长、颜色与毫米深度。接收端校验每个包的字节数和 SHA-256，完全从收到的字节反投影着色表面、增量写盘，再从归档读回地图。没有向接收端提供预制地图。虚拟相机的观察姿态由电脑决定。跟车 STTN 实验和链路建图实验分别计时；归档保存几何及观测颜色。

链路用应用层调度模拟固定单程传播时间和有限吞吐。每包的放行时间包括前包排队和本包的传输时间，较早的数据在传播时车端可以继续采集。以下时间从仿真车端曝光发布算到接收电脑首次确认桌面地图预览，包含编码、排队、传输、接收端建图、磁盘读回和显示。两端共用单调时钟。测试中没有接入公网、实验室服务器或实车，也没有模拟随机丢包、重连及云端至另一台操作终端的下行。

[单程延迟 2 秒时的实际回看录屏](delayed-review.mp4) · [本机打开通过 TCP 接收的数据建成的地图](Open-Received-Map.cmd) · [历史视角截图](network-review.jpg)

录屏左侧拖回第 1.5 秒并转动观察方向，右上仍显示最近收到的前视观测，右下展示刚写盘的地图。右上绿色数字为绘制时最新观测的年龄。录屏从首个可见地图画面开始，启动等待未剪入视频，计时记录保留该等待。录屏使用正常的窗口鼠标绑定，实际抓取 Windows 合成后的窗口像素。可双击启动器，拖时间轴、左键旋转、右键平移、滚轮缩放。

原始六向 PNG 数据以测试频率发送，等效载荷约 85.18 Mbps。普通链路测试每方向每隔 3 个像素取样（214×214），颜色用 JPEG，深度用无损 PNG 保存量化后的毫米值，约 3.53 Mbps。低带宽档每隔 5 个像素取样（128×128），继续发送六个方向及 2 Hz 时间序列。取样与有损颜色会减少细节。

| 单程附加延迟及带宽 | 车端载荷 | 采集至地图上屏 P50 / P95 | 最后一包上屏时的年龄 |
|---|---:|---:|---:|
| 0 秒，100 Mbps | 3.53 Mbps | 0.24 / 0.65 秒 | 0.24 秒 |
| 2 秒，10 Mbps | 3.53 Mbps | 2.41 / 2.63 秒 | 2.40 秒 |
| 2 秒，2 Mbps | 3.53 Mbps | 7.36 / 13.34 秒 | 13.84 秒 |
| 2 秒，2 Mbps，低带宽档 | 1.63 Mbps | 2.61 / 2.77 秒 | 2.64 秒 |

四档各接收 29/29 个完整包。普通档三次建图均有 1,419,354 个表面样本，含各块哈希的归档索引 SHA-256 相同。低带宽档为 883,134 个样本。本次按已知带宽手动切档；自动估计链路及切档尚未测试。10 Mbps 延迟实验中，单看收齐到可读的地图落盘中位数为 45 ms，收齐到预览上屏为 120 ms。传输程序退出后用独立进程打开地图，从路线末端跳回起点并转动视角，三次桌面检查均成功。低带宽档首次运行中有一帧未通过桌面取样，中止后从空目录重跑，表中为完成全程的记录。

[100 Mbps 记录](network-baseline.json) · [10 Mbps 记录](network-10mbps.json) · [2 Mbps 普通档](network-2mbps.json) · [2 Mbps 低带宽档](network-2mbps-compact.json)

落地建议是车辆保留带采集时间和序号的原始日志，链路较窄时优先送轻量地图包及任务相关传感器读数，恢复后补传高精度数据。在电脑端缓存地图后，切视角时无需等车辆应答。界面应显示区域最近观测时间，便于区分历史情况和当前状态。本次没有辐射或气体传感器数据，真实厂区遮挡、长时间断网补传和动态场景仍待验证。

## 复跑

工作区根目录执行。实验输出目录应是新的目录。地图写入对应输出下的 map 文件夹。在地图查看器中打开该文件夹的 index.json 对应归档。

```powershell
$py = 'f-private/kitti-v75/env/Scripts/python.exe'
$src = 'agent-f/cfsd/neural-graphics'
& $py -Bu "$src/welding_temporal.py" f-private f-private/factory/meeting-repeat --kind depth --factory
& $py -Bu "$src/welding_meeting.py" f-private f-private/factory/meeting-films --factory-run f-private/factory/meeting-repeat
& $py -Bu "$src/factory_delayed_map.py" f-private f-private/factory/net-repeat --delay 2 --mbps 10 --record
& $py -Bu "$src/factory_delayed_map.py" f-private f-private/factory/net-low-repeat --delay 2 --mbps 2 --stride 5
& $py -Bu "$src/welding_explore.py" f-private f-private/factory/net-repeat/map --open
```
