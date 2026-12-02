# F · 在已恢复覆盖的地图交车辆轨迹修正版

接续当前 Windows 5070 Ti 本机现场。成果分支 exec/diy-f-neural-graphics，任务基线 06aef9770cc106b33885f17afbbfb66363abfe7d。仅在 cfsd/neural-graphics/ 和 reports/DIY-F/round7/ 内提交。

依赖已齐，主 F 在自己的 5070 Ti 会话领取。复用当前 1,500 步 checkpoint、原始动态层与相机路径。按以下顺序在各自解压目录运行，保留旧导出和成片。

1. 用 [D 的固定导出包](https://raw.githubusercontent.com/tsihaolan-bit/diy-tesla-fsd-reality-view/2052cb4beeb697cad6d110724ce4b91d94f5df7e/reports/DIY-D/round7/coverage/KITTI-coverage.zip) 运行 `Coverage-KITTI.cmd`，参数为本机已有 f-private 目录。用含 timeline.motionTracks 的本次输出作为 $Coverage。
2. 用 [E 的固定捕获包](https://raw.githubusercontent.com/tsihaolan-bit/diy-tesla-fsd-reality-view/1a199b55709e2a829a835803389a84c618f2c3ce/reports/DIY-E/round7/trained-capture/CFSD-Trained-Capture.zip) 在 PowerShell 执行 `.\Capture-Trained-KITTI.cmd --follow --coverage $Coverage --no-diagnostics`。
3. 与 0e61cac 已发布的修复画面同镜头、同模式、同数据时刻并列，交 0–5 秒原速 MP4。关注 0.70、1.30、3.60 秒车辆旧轮廓及路面、墙面覆盖，结果按实际画面描述。已有对照视频直接复用。成果分支报告首行给成片直链并记录 D/E 版本。
