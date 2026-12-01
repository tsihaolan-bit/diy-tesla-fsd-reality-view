# DIY-P0-A-001 · 原版合成街景复现与部署

| 调度项 | 正式约定 |
|---|---|
| 版本 | v1.0，DIY Reality View First 首发 |
| 唯一执行者 | Agent A |
| 任务发布分支 | `taskA`，由 MAINLINE 维护 |
| 成果提交分支 | `exec/diy-a-repro` |
| 开发基线 | DIY Fork `f85a15bfb09632c1699358f60fde584cc8795bbe` |
| 允许提交 | `cfsd/repro/`、`reports/DIY-A/` |

## 领取与交付

Agent A 读取本单后，在自己的运行环境回报任务 ID、版本、基线及成果分支。使用独立检出，从上述固定基线建立成果分支；若已有同名分支，先核实来源与已有工作。仅推送自己的成果分支。交付报告为 `reports/DIY-A/RESULT.md`。任务版本由 Git 提交固定，后续调整追加到 HISTORY.md。

## 背景与已有成果

Phase 0 首先复现 DIY 原版合成 3D 场景和浏览器观察体验。后续分阶段验证笔记本真实场景、自有传感器、视觉增强和弱通信协同。16 项 CPU 测试已复验。沿用预检、子进程日志、可重跑命令和产物检查；StreetNVS CLI、49/81 帧与权重仅留作后续对照。旧 dry-run 的 error 为对象，B 的校验器要求字符串。 [旧实现](https://github.com/tsihaolan-bit/Challenger_localVLM/tree/ba25930562984e1fb95b7aada60d74195d357267/nvs/repro) · [旧结果与原始证据](https://github.com/tsihaolan-bit/Challenger_localVLM/blob/ba25930562984e1fb95b7aada60d74195d357267/reports/NVS-A/RESULT.md)

## 本轮目标

首个可演示结果由你负责。按 README、REPRODUCE.md，实际运行 tests/web3d_synth.py、tools/export_web3d.py 和原版 viewer/viewer3d.html。从小场景扩至原版示例；分开记录场景生成、导出、网页加载与播放。准备 Linux 实测步骤、Windows/WSL2 差异和可在本地执行的 GPU 预检/复现命令，Phase 1 才运行真实数据。

不等 B–F 的开发分支。首版对外演示使用有授权的车模或几何占位；分别记录原版与替代资产的画面。

## 输入、输出与对接

输入为原版合成器参数与固定版本源码；交给 E、F 可重建的 bundle 路径、timeline.json、static.spz、动态对象与前视图，相对 URL、启动命令及依赖版本。合成街道标明程序构造。

本轮交换数据保留 scene/snapshot 标识、源帧、采集时钟域和最后观测时刻；使用完成时钟时单独标明。原版 timeline 的 t 保持相对秒，精确纳秒和时钟映射放在旁路元数据中，跨 JavaScript 边界用无损表示。原始观测、几何重建、AI 修复、AI 补全分别标注；历史/当前确认状态单独表达。只在适用接口添加元数据，保持原版文件可读。

## 验收与测试

在全新私有目录用一条入口生成并检查帧数、姿态和非空 SPZ；用支持 WebGL2 的浏览器实际打开，保存含可辨识场景的截屏、相机跟随/俯视与播放变化证据。检查控制台、资源失败、CDN/离线条件。仅 HTTP 200 或成功导出时，把浏览器项标为未通过或未做。GPU 脚本缺设备、模型或数据时要退出并说明原因。

在 `RESULT.md` 逐项写 PASS、FAIL 或未做，给出固定输入、命令、软件版本、原始输出、已知偏差和复现方法。区分本机实测、引用的上游实测、推断及未验证。提供基线/成果 SHA、完整 diff 的文件清单、所有提交和依赖安装范围。其他组未交付时可以先用同格式 fixture，真实跨组测试单列。发布、领取、开工、交付、通过审核分别记账。

## 工程、资源与许可边界

允许在专属目录增量开发封装、小样、测试及文档。引用原版入口，依赖和临时产物放私有工作区。禁止改写原版核心、共享前端、全局环境或依赖、任务发布分支及其他人的目录。Challenger_localVLM、localplanner、旧成果分支均只读。禁止修改任何 main、合并分支、访问封存材料、连接实验室 GPU，或下载大型权重与完整数据集。当前仅在云端 CPU 工作，笔记本 GPU 后续另安排；约 12 GB 是设计预算，实际硬件及可用显存需核实。

登记用到的第三方代码、模型、数据及资产的来源、版本与许可证，保留 NOTICE。DIY 源码为 Apache-2.0，场景和权重各有条款；原自车 GLB 授权未核实，不把它打包进新发布物。AI 增强区域不可作为高危现场事实或车控输入。[上游许可清单](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/f85a15bfb09632c1699358f60fde584cc8795bbe/LICENSES.md)

MAINLINE 以指定基线对每个提交及最终完整 Git diff 核对授权目录、删除、改名、合并与分支来源。确认原项目冻结底座哈希和环境变动证据。越界即停止批准，通知负责人，由本组在自己的分支修正。正式集成另行批准。
