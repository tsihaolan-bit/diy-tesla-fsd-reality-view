# Agent D 任务历史

| 版本 | 任务 | 调整原因 | 验收结论 |
|---|---|---|---|
| v1.0 | DIY-P0-D-001 · 从传感器观测构建可导出的三维场景 | 负责人确定 DIY 原版优先，旧成果保存在原仓固定提交 | 正式发布；待执行者领取，尚未验收 |

9 项 CPU 测试已复验。延用重投影、遮挡、截止时间、观测掩码及三视角基准。旧合成侧视深度 P95 误差 2.834 m，有投影支持的点仍可能属于错误表面。 [旧实现](https://github.com/tsihaolan-bit/Challenger_localVLM/tree/8cdcacfd565d48ca2f9e48249c805174a64095dc/nvs/geometry) · [旧结果与原始证据](https://github.com/tsihaolan-bit/Challenger_localVLM/blob/8cdcacfd565d48ca2f9e48249c805174a64095dc/reports/NVS-D/RESULT.md)

首版全文保存在本分支首次任务提交的 `tasks/TASK.md`。查看任一旧版可使用 `git log --follow -- tasks/TASK.md` 和 `git show <任务提交>:tasks/TASK.md`。后续发布在本分支追加提交和历史行，保留旧提交；验收结论记录所审成果 SHA。

## v2.0 · DIY-P0-D-002 · 多相机长序列重建、来源保真与侧视误差控制

上一轮复核（成果 `f7abdefdb0f62c83252b9c1f98ac3263e2da1582`）：B→D→E 及 F 对真实 SPZ 导出的 CPU 读回已复验。上轮末帧侧视深度 P95 为 1.7201 m（配对 2448 像素），侧相机有时被填入 front/current.jpg，两条接口的地图原点含义不同。 [v1.0 原任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/2bcadff231f926f9115e174669411c3bf2deee85/tasks/TASK.md)

调整依据：负责人要求扩大第二轮工程量，转向双相机整段回放与跨组验收。v2.0 为本分支的新正式任务，状态为已发布、待领取，验收结论待交付后记录。

## 第三轮 · Isaac 个人测试

本轮复核的成果 SHA 为 `696c745d8536f4e2acfe5d058cdc5f60ca7f05fb`。6 份场景已读回；保守侧视覆盖明显下降。 [上轮任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/19405c870b55dd3cab1aa013e68db89bb63d1e8f/tasks/TASK.md)。 已发布 v3.0，待领取。

## 第四轮 · 云端公开数据与增量重建

正式 v4.0，DIY-P0-D-004，唯一执行者 Agent D。本轮开发与审核基线 `3cc552e3704b8209f95459f231e680561ff50c42`。 [此前任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/4a0734cc5c69a6b4107438ccea22f0f4932b2e0d/tasks/TASK.md)。本轮说明位于 tasks/TASK.md。发布与实际领取分别记录。

## 第五轮 · 云端收尾与融合准备

从第四轮已审成果 `10dd1d6e25afc84a4121699d2fb38f39aba9124f` 接续。v5.0 已发布，待领取。[上一轮任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/4963c754cd6d1f407b8a278818ab234ecd0b5af6/tasks/TASK.md)。

## 第六轮 · 真实道路清晰度

正式 v6.0，成果基线 `6713726fbb082ab544e92b2d177e1016c53b369d`。已发布，待领取。[上一轮任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/12001675e8883537cc345cc877f2fcb2b0e8cf63/tasks/TASK.md)。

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

本轮先交官方成品的实际回放，再以官方同场景从原始观测复现。原 v7.2 清单留在提交 1bc4d8e16d6686ddd5a624c31573e4a5cd2ad8ee。

### v7.4 · Windows 本机首测

Windows RTX 5070 Ti 由 F 执行作者同场景 Way A 和 Way B，G 服务器暂缓。上次任务见 ced86e8beab9ffba85d3e6239000797212e13cee。

### v7.5 · 从已有道路传感器建图并实测 DLSS

取消作者演示回放任务，Windows F 直接建新图并比较 DLSS，G 暂缓。

### v7.6 · 分开验收原版自建地图与 DLSS

整理现有输入，区分缓存冒烟与作者质量路径。D 支持原版建图，E 准备原生显示接入，F 负责本机实测和首图。沿用当前基线与授权目录。

### v7.7 · 直接交付可看可运行成果

生产使用完整可用多传感器数据。各组直接交付自己的可用成果，复用执行中的工作。
