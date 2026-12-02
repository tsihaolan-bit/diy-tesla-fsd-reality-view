# DIY-P0-C-007 · KITTI 自建地图及 DLSS 实测

正式 v7.5，唯一执行者 Agent C。任务分支 taskC，成果分支 exec/diy-c-enhance。开发与审核基线 `44acab85635c0da78707476ea033e10ffefb8a13`。仅可写 cfsd/enhance/ 和 reports/DIY-C/round7/，本轮交付入口 reports/DIY-C/round7/RESULT.md。

## 本组执行

用 B 的同期右相机及固定裁切检查自己建的地图和 F 的 DLSS 实际输出；同一相机姿态比较原生、普通放大、SR。逐帧看标线、围墙、细车边、拖尾、闪烁；单列地图中的残影与时域重建新增残影。模型融合暂缓。

## 共同目标与保护

本轮目标是在用户 Windows RTX 5070 Ti 上，用项目已找到的真实 KITTI Raw 0009 数据和原版 DIY 方法自建地图，再试 DLSS 对该地图的实时显示能带来多少收益。参考观感为 FSD v15 Reality，验收使用相同镜头、可重复的画质和性能证据。取消 v7.4 的 Pittsburgh 成品和官方 Demo 录像交付。G 服务器继续暂缓，Isaac 后续另排。
读取 B 的固定交接 https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/51d306c9edbbcd811ca4d123d21ba2d20f81d299/reports/DIY-B/round7/HANDOFF.md 。DIY 的干净上游版本为 f85a15bfb09632c1699358f60fde584cc8795bbe；数据适配和独立 DLSS 显示接入是本轮范围，地图继续由原版算法生成。优先复用原版和 NVIDIA 官方工具，无 GPU 的组准备输入与验收。使用硬件支持的官方接口实际评估 SR；GPU 可用、浏览器视频超分或 SDK 样例成功不能替代实际场景结果。若深度、运动矢量或 API 互操作尚不具备，明确待补项并保留原生结果。输出数据、模型、显存、依赖及磁盘按实测登记。
沿用原分支、授权目录及保护要求，第三方源码只读，缓存、权重和录像放私有目录。不得修改 main、Challenger_localVLM、共享前端或全局环境。按基线审核完整 diff、逐提交、删除、越权、合并及冻结哈希，正式集成须负责人明确批准。
