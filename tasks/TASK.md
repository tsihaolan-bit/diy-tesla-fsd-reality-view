# F · 先分享当前实机成品，再运行 D、E 的结果

接续当前 Windows 5070 Ti 本机现场。成果分支 exec/diy-f-neural-graphics，任务基线 06aef9770cc106b33885f17afbbfb66363abfe7d。仅在 cfsd/neural-graphics/ 和 reports/DIY-F/round7/ 内提交。

先完成现有推送任务：e251306 已记录了 KITTI-0009-SRQ.mp4 和 compare.png，优先发布本机已有、与用户所见相符的成品，在 RESULT.md 顶部给可直接打开的链接和实际模式、输出尺寸。若已有可访问链接，直接沿用。随后复用现有 51 组 KITTI 缓存：D 有训练后场景则直接打开；D 仅有 CPU 则用其入口在 5070 Ti 跑一次训练、保留 checkpoint 并导出。接上 E 的连续回放，把同一段路跟车至小角度侧后的实际效果以正常速度交给用户。先到的产物先用，已完成的步骤直接复用。

使用独立任务仓、原授权目录和成果分支。原项目及共享环境保护要求继续有效。
