# DIY-P0-F-007 · KITTI 自建地图及 DLSS 实测

正式 v7.6，唯一执行者 Agent F，首测设备为用户 Windows 电脑上的 RTX 5070 Ti。任务分支 taskF，成果分支 exec/diy-f-neural-graphics，远端审核基线 `06aef9770cc106b33885f17afbbfb66363abfe7d`。先登记本机分支、HEAD 和已有工作，必要时用独立检出保留现场。本轮报告 reports/DIY-F/round7/RESULT.md；本人授权目录为 cfsd/neural-graphics/ 与 reports/DIY-F/round7/。

## 本组执行

优先取得第一份自己的地图。使用 B 的 41 帧 CAM02 rig、D 的作者源码命令，在本机 Windows RTX 5070 Ti 从原始观测运行；可以直接开工，不用等云端更新。独立缓存，核实原版深度推理、动态掩码及训练是否真实运行。能打开的首个地图立即交路径、命令、哈希、配置与原生跟随/侧视样图，明确训练前或后；随后交原版训练和车辆处理后的同机位结果，检查当前车、旧车位、路面及围墙。若已执行这些步骤，直接交已有实物。首图与后续 DLSS 解耦。使用同一固定地图和轨迹，先核对原生后端的无 DLSS 画面与原版 Viewer，再在同一原生后端测原分辨率、低分辨率普通放大、同内外分辨率的 DLSS SR Quality。交真实 SDK 执行证据和帧时间；将 GPU 帧时间与整段生成用时分别报告。若原版阶段阻塞，记录确切步骤；若原生桥接尚缺能力，先交 DIY 图和缺口，E 并行协助。不把视频后处理或第五轮快图列为本场景 DLSS 结果。

## 共同目标与保护

本轮目标是在用户 Windows RTX 5070 Ti 上，用项目已找到的真实 KITTI Raw 0009 数据和原版 DIY 方法自建地图，再试 DLSS 对该地图的实时显示能带来多少收益。参考观感为 FSD v15 Reality，验收使用相同镜头、可重复的画质和性能证据。取消 v7.4 的 Pittsburgh 成品和官方 Demo 录像交付。G 服务器继续暂缓，Isaac 后续另排。
读取 B 的固定交接 https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/51d306c9edbbcd811ca4d123d21ba2d20f81d299/reports/DIY-B/round7/HANDOFF.md 。DIY 的干净上游版本为 f85a15bfb09632c1699358f60fde584cc8795bbe；数据适配和独立 DLSS 显示接入是本轮范围，地图继续由原版算法生成。优先复用原版和 NVIDIA 官方工具，无 GPU 的组准备输入与验收。使用硬件支持的官方接口实际评估 SR；GPU 可用、浏览器视频超分或 SDK 样例成功不能替代实际场景结果。若深度、运动矢量或 API 互操作尚不具备，明确待补项并保留原生结果。输出数据、模型、显存、依赖及磁盘按实测登记。
沿用原分支、授权目录及保护要求，第三方源码只读，缓存、权重和录像放私有目录。不得修改 main、Challenger_localVLM、共享前端或全局环境。按基线审核完整 diff、逐提交、删除、越权、合并及冻结哈希，正式集成须负责人明确批准。
