# DIY-P0-F-007 · KITTI 自建地图及 DLSS 实测

正式 v7.5，唯一执行者 Agent F，首测设备为用户 Windows 电脑上的 RTX 5070 Ti。任务分支 taskF，成果分支 exec/diy-f-neural-graphics，远端审核基线 `06aef9770cc106b33885f17afbbfb66363abfe7d`。先登记本机分支、HEAD 和已有工作，必要时用独立检出保留现场。本轮报告 reports/DIY-F/round7/RESULT.md；本人授权目录为 cfsd/neural-graphics/ 与 reports/DIY-F/round7/。

## 本组执行

你是唯一硬件执行端。用 Windows RTX 5070 Ti，在已有兼容隔离环境中从 KITTI 0009 原始观测实跑作者源码。B 的交接见共同入口。先用 run.py rig --rig 指向含 rig.json 的目录，按官方 recipe 开启动静分流；按 REPRODUCE.md 适用顺序训练高斯、处理车辆轨迹、导出新地图。交付自己生成的 bundle/SPZ、哈希、本机可打开路径和命令。随后在同一地图上验证 DLSS。查本机既有原生渲染项目，优先复用可读相同地图的 D3D12 或 Vulkan 后端和 NVIDIA 官方 SDK/示例。仅在 F 授权目录做最小显示桥接。先验证原生关闭 DLSS 与 DIY Viewer 的视角/几何一致，并对照原生目标分辨率、低分辨率普通放大、同输入同目标尺寸 DLSS Super Resolution Quality。提供颜色、深度、运动矢量、抖动与相机切换时历史重置；检查移动车辆矢量与透明 splat 的深度/运动一致性。记录 SDK 实际执行、renderer/显卡、内外分辨率、同轨迹逐帧输出、GPU 帧时间 P50/P95、峰值显存及建图墙钟。基础 SR 成功后，若仍受渲染帧率限制，另行单测 Frame Generation，分别记真实和生成帧率及延迟。已有工作或样例只能作接入验证，最终 A/B 必须用本次自己建的同一份地图。若本机工具链或资源阻塞，先交已生成地图、实跑阶段和具体错误。

## 共同目标与保护

本轮目标是在用户 Windows RTX 5070 Ti 上，用项目已找到的真实 KITTI Raw 0009 数据和原版 DIY 方法自建地图，再试 DLSS 对该地图的实时显示能带来多少收益。参考观感为 FSD v15 Reality，验收使用相同镜头、可重复的画质和性能证据。取消 v7.4 的 Pittsburgh 成品和官方 Demo 录像交付。G 服务器继续暂缓，Isaac 后续另排。
读取 B 的固定交接 https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/51d306c9edbbcd811ca4d123d21ba2d20f81d299/reports/DIY-B/round7/HANDOFF.md 。DIY 的干净上游版本为 f85a15bfb09632c1699358f60fde584cc8795bbe；数据适配和独立 DLSS 显示接入是本轮范围，地图继续由原版算法生成。优先复用原版和 NVIDIA 官方工具，无 GPU 的组准备输入与验收。使用硬件支持的官方接口实际评估 SR；GPU 可用、浏览器视频超分或 SDK 样例成功不能替代实际场景结果。若深度、运动矢量或 API 互操作尚不具备，明确待补项并保留原生结果。输出数据、模型、显存、依赖及磁盘按实测登记。
沿用原分支、授权目录及保护要求，第三方源码只读，缓存、权重和录像放私有目录。不得修改 main、Challenger_localVLM、共享前端或全局环境。按基线审核完整 diff、逐提交、删除、越权、合并及冻结哈希，正式集成须负责人明确批准。
