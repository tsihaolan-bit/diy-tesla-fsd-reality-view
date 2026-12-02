# DIY-P0-E-007 · KITTI 自建地图及 DLSS 实测

正式 v7.6，唯一执行者 Agent E。任务分支 taskE，成果分支 exec/diy-e-viewer。开发与审核基线 `77ef8577551aafff98ece7505a8d54e1e36a2731`。仅可写 cfsd/viewer/ 和 reports/DIY-E/round7/，本轮交付入口 reports/DIY-E/round7/RESULT.md。

## 本组执行

承担 DLSS 显示接入的云端准备。先查本机已有方案与可复用的 D3D12/Vulkan 渲染器（本机信息由 F 提供），并行核实能读同一 SPZ、当前车辆层、相机轨迹，以及能向官方 SDK 提供场景颜色、有效深度、运动矢量、相机抖动和历史重置。列明现成接口、缺口和最小接入步骤；可在本组独立目录准备资产绑定与回放夹具。复用既有成果，不另开 WebGL 优化。最终同机路线由 F 实测，向 F 交固定轨迹与命令。

## 共同目标与保护

本轮目标是在用户 Windows RTX 5070 Ti 上，用项目已找到的真实 KITTI Raw 0009 数据和原版 DIY 方法自建地图，再试 DLSS 对该地图的实时显示能带来多少收益。参考观感为 FSD v15 Reality，验收使用相同镜头、可重复的画质和性能证据。取消 v7.4 的 Pittsburgh 成品和官方 Demo 录像交付。G 服务器继续暂缓，Isaac 后续另排。
读取 B 的固定交接 https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/51d306c9edbbcd811ca4d123d21ba2d20f81d299/reports/DIY-B/round7/HANDOFF.md 。DIY 的干净上游版本为 f85a15bfb09632c1699358f60fde584cc8795bbe；数据适配和独立 DLSS 显示接入是本轮范围，地图继续由原版算法生成。优先复用原版和 NVIDIA 官方工具，无 GPU 的组准备输入与验收。使用硬件支持的官方接口实际评估 SR；GPU 可用、浏览器视频超分或 SDK 样例成功不能替代实际场景结果。若深度、运动矢量或 API 互操作尚不具备，明确待补项并保留原生结果。输出数据、模型、显存、依赖及磁盘按实测登记。
沿用原分支、授权目录及保护要求，第三方源码只读，缓存、权重和录像放私有目录。不得修改 main、Challenger_localVLM、共享前端或全局环境。按基线审核完整 diff、逐提交、删除、越权、合并及冻结哈希，正式集成须负责人明确批准。
