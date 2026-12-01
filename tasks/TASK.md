# DIY-P0-B-001 · 车辆观测与自定义相机 Rig 适配

| 调度项 | 正式约定 |
|---|---|
| 版本 | v1.0，DIY Reality View First 首发 |
| 唯一执行者 | Agent B |
| 任务发布分支 | `taskB`，由 MAINLINE 维护 |
| 成果提交分支 | `exec/diy-b-sensors` |
| 开发基线 | DIY Fork `f85a15bfb09632c1699358f60fde584cc8795bbe` |
| 允许提交 | `cfsd/sensors/`、`reports/DIY-B/` |

## 领取与交付

Agent B 读取本单后，在自己的运行环境回报任务 ID、版本、基线及成果分支。使用独立检出，从上述固定基线建立成果分支；若已有同名分支，先核实来源与已有工作。仅推送自己的成果分支。交付报告为 `reports/DIY-B/RESULT.md`。任务版本由 Git 提交固定，后续调整追加到 HISTORY.md。

## 背景与已有成果

Phase 0 首先复现 DIY 原版合成 3D 场景和浏览器观察体验。后续分阶段验证笔记本真实场景、自有传感器、视觉增强和弱通信协同。12 项 CPU 测试已复验。复用标定、时序筛选、RGB-D/LiDAR 测试和合成源数据；原 StreetNVS 视频编码退居可选。旧 schema 只接受米，无法读取 D 的毫米深度，结果时钟与 C/D/E 不一致。 [旧实现](https://github.com/tsihaolan-bit/Challenger_localVLM/tree/bc3be80510dbdc7de5f8258ca005e6766d3e54e9/nvs/sensors) · [旧结果与原始证据](https://github.com/tsihaolan-bit/Challenger_localVLM/blob/bc3be80510dbdc7de5f8258ca005e6766d3e54e9/reports/NVS-B/RESULT.md)

## 本轮目标

以 rv/sources.py 的 load_rig 为准，用单相机及不同于 AV2 的多相机示例构造 rig.json。保留原始时钟和空间原点，使 DIY 的相对秒、相对平移可还原。为注册深度、LiDAR、有效区提供独立 sidecar。由 B 维护本轮交换格式的示例与校验；用映射处理旧字段冲突，拒绝冲突或含义未知的记录。

可读取公开开发用 ROS/Isaac 接口说明。保留实车标定空缺，禁止用理想外参代替已测数据。

## 输入、输出与对接

输入为 RGB、可选深度/点云、各自采集时刻、K、外参、车辆位姿与截止时间；输出原版 rig.json（cams 的 K、size、T_ego_cam 及每相机 frames 中的 t、path、T_world_ego）和同快照辅助数据。将可回放小样与命令交给 D、E，定义深度单位/无效值、像素中心、遮罩极性、完成时钟、错误与按帧掩码格式。

本轮交换数据保留 scene/snapshot 标识、源帧、采集时钟域和最后观测时刻；使用完成时钟时单独标明。原版 timeline 的 t 保持相对秒，精确纳秒和时钟映射放在旁路元数据中，跨 JavaScript 边界用无损表示。原始观测、几何重建、AI 修复、AI 补全分别标注；历史/当前确认状态单独表达。只在适用接口添加元数据，保持原版文件可读。

旧 B 的 fixture 使用合法传感器 ID `synthetic_lidar`，旧 D 只接受字面值 `lidar`。用实际传感器 ID、坐标定义和外参进行映射；同一份 B 样例必须通过 D 的消费入口。禁止只改名字绕过坐标验证。

## 验收与测试

从只读旧 B、D 样例及单目缺深度样例重建数据，实际调用未修改的 load_rig。验证米/毫米同一点、非单位外参、错时和未来帧、缺相机、非法矩阵、原点/时间往返；对 A 的 error 对象、C/D/E 的时钟字段、视频与 PNG 掩码提供确定映射或明确拒绝。用双方可执行的同一已知点测试 B、D 的半像素约定。

在 `RESULT.md` 逐项写 PASS、FAIL 或未做，给出固定输入、命令、软件版本、原始输出、已知偏差和复现方法。区分本机实测、引用的上游实测、推断及未验证。提供基线/成果 SHA、完整 diff 的文件清单、所有提交和依赖安装范围。其他组未交付时可以先用同格式 fixture，真实跨组测试单列。发布、领取、开工、交付、通过审核分别记账。

## 工程、资源与许可边界

允许在专属目录增量开发封装、小样、测试及文档。引用原版入口，依赖和临时产物放私有工作区。禁止改写原版核心、共享前端、全局环境或依赖、任务发布分支及其他人的目录。Challenger_localVLM、localplanner、旧成果分支均只读。禁止修改任何 main、合并分支、访问封存材料、连接实验室 GPU，或下载大型权重与完整数据集。当前仅在云端 CPU 工作，笔记本 GPU 后续另安排；约 12 GB 是设计预算，实际硬件及可用显存需核实。

登记用到的第三方代码、模型、数据及资产的来源、版本与许可证，保留 NOTICE。DIY 源码为 Apache-2.0，场景和权重各有条款；原自车 GLB 授权未核实，不把它打包进新发布物。AI 增强区域不可作为高危现场事实或车控输入。[上游许可清单](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/f85a15bfb09632c1699358f60fde584cc8795bbe/LICENSES.md)

MAINLINE 以指定基线对每个提交及最终完整 Git diff 核对授权目录、删除、改名、合并与分支来源。确认原项目冻结底座哈希和环境变动证据。越界即停止批准，通知负责人，由本组在自己的分支修正。正式集成另行批准。
