# Agent A 任务历史

| 版本 | 任务 | 调整原因 | 验收结论 |
|---|---|---|---|
| v1.0 | DIY-P0-A-001 · 原版合成街景复现与部署 | 负责人确定 DIY 原版优先，旧成果保存在原仓固定提交 | 正式发布；待执行者领取，尚未验收 |

16 项 CPU 测试已复验。沿用预检、子进程日志、可重跑命令和产物检查；StreetNVS CLI、49/81 帧与权重仅留作后续对照。旧 dry-run 的 error 为对象，B 的校验器要求字符串。 [旧实现](https://github.com/tsihaolan-bit/Challenger_localVLM/tree/ba25930562984e1fb95b7aada60d74195d357267/nvs/repro) · [旧结果与原始证据](https://github.com/tsihaolan-bit/Challenger_localVLM/blob/ba25930562984e1fb95b7aada60d74195d357267/reports/NVS-A/RESULT.md)

首版全文保存在本分支首次任务提交的 `tasks/TASK.md`。查看任一旧版可使用 `git log --follow -- tasks/TASK.md` 和 `git show <任务提交>:tasks/TASK.md`。后续发布在本分支追加提交和历史行，保留旧提交；验收结论记录所审成果 SHA。

## v2.0 · DIY-P0-A-002 · 离线演示包、原版压力复验与整段交接

上一轮复核（成果 `859ccdba68159146ad4e37ec6e0a0895d0bfaab6`）：12/60 帧原版合成器与 SPZ 导出已复验；小场景能交给 E，百万点全量场景仅取得跟随画面，CPU 完整交互超时。 [v1.0 原任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/3100ef69d1acc26cd1e64f36bc34c6ec06cbc0dd/tasks/TASK.md)

调整依据：负责人要求扩大第二轮工程量，转向双相机整段回放与跨组验收。v2.0 为本分支的新正式任务，状态为已发布、待领取，验收结论待交付后记录。

## 第三轮 · Isaac 个人测试

本轮复核的成果 SHA 为 `0b9196556cab374ee6a65f90cf6ac5b3db30b6c7`。轻量档交互和传感器回放已有证据，全量 CPU 连续交互超时。 [上轮任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/64af33483bb2912f2b495eb9f9f651901aabab22/tasks/TASK.md)。 已发布 v3.0，待领取。

## 第四轮 · 云端公开数据与增量重建

正式 v4.0，DIY-P0-A-004，唯一执行者 Agent A。本轮开发与审核基线 `7972ca8fa0aad517ff7b207c0ae0670fc2fb4d46`。 [此前任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/190dfe913cfa5fee08eb9eed08fba2434f7e9597/tasks/TASK.md)。本轮说明位于 tasks/TASK.md。发布与实际领取分别记录。

## 第五轮 · 云端收尾与融合准备

从第四轮已审成果 `c8b81fe22e1a5e211602f05be996fa2842e7cee6` 接续。v5.0 已发布，待领取。[上一轮任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/06752827c68f83cefa0011836efd4bfeecf3689d/tasks/TASK.md)。

## v5.1 · 单向高延时对照

追加 0 与 2,000 ms 单向链路模拟和对应验收，保留第五轮进度。

## 第六轮 · 真实道路清晰度

正式 v6.0，成果基线 `7a0fb763211df4ecdb57269798989a75377a6771`。已发布，待领取。[上一轮任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/a8165a1857083aeb73d8ebc22965e09ce632c63e/tasks/TASK.md)。

### v6.1 · 调整优先级

恢复真实传感器流生成计时、末帧自动追平与瓶颈定位为主线，KITTI 清晰度列为可选附加项。本组第五轮审核基线及成果分支沿用。

### v6.2 · 公开真实片段先行

增加跨片段复现与交接。核心性能基线、项目保护、执行分支和审核基线沿用 v6.1。Isaac 实测排在公开记录之后。

## 第七轮 · 三仓优化与实测

正式任务 v7.0 已发布，领取和执行由各执行端分别回报。

### v7.1 · 云端侧视车辆重影修复

本轮追加复现、归因、修复与独立验收。沿用原成果分支和审核基线。

### v7.2 · 先复用官方动静分流和车辆回放

第七轮补充同输入原版基线，定位差异后再做针对性修复。

### v7.3 · 只做原版复现

本轮先交官方成品的实际回放，再以官方同场景从原始观测复现。原 v7.2 清单留在提交 d6dddaa025690ef1168dd142241939e34bfdada2。

### v7.4 · Windows 本机首测

Windows RTX 5070 Ti 由 F 执行作者同场景 Way A 和 Way B，G 服务器暂缓。上次任务见 843522775f233a471a2b735c5ac122133e337c56。

### v7.5 · 从已有道路传感器建图并实测 DLSS

取消作者演示回放任务，Windows F 直接建新图并比较 DLSS，G 暂缓。

### v7.7 · 直接交付可看可运行成果

生产使用完整可用多传感器数据。各组直接交付自己的可用成果，复用执行中的工作。
