# Agent C 任务历史

| 版本 | 任务 | 调整原因 | 验收结论 |
|---|---|---|---|
| v1.0 | DIY-P0-C-001 · 低显存图像修复与异步增强 | 负责人确定 DIY 原版优先，旧成果保存在原仓固定提交 | 正式发布；待执行者领取，尚未验收 |

10 项 CPU 测试已复验，含缩小的原版模块与 1/2/4/6 个 CPU 逻辑分片。沿用独立参考、数值等价、计时与失败记录；暂缓 StreetNVS 多卡分片开发。 [旧实现](https://github.com/tsihaolan-bit/Challenger_localVLM/tree/7407aa5d2149adcb812543d843635cff7bb9506a/nvs/inference) · [旧结果与原始证据](https://github.com/tsihaolan-bit/Challenger_localVLM/blob/7407aa5d2149adcb812543d843635cff7bb9506a/reports/NVS-C/RESULT.md)

首版全文保存在本分支首次任务提交的 `tasks/TASK.md`。查看任一旧版可使用 `git log --follow -- tasks/TASK.md` 和 `git show <任务提交>:tasks/TASK.md`。后续发布在本分支追加提交和历史行，保留旧提交；验收结论记录所审成果 SHA。

## v2.0 · DIY-P0-C-002 · 将画质增强接入 D 的真实交付格式并交给 E

上一轮复核（成果 `8c0647298e7034b1c19bebc752c3a9063580cfed`）：CPU 异步队列、关键帧回退、修复与补全掩码已复验；上轮使用本组合成帧。D 交付的半整数像素中心、相机位姿方向与 C 的入口需显式转换。 [v1.0 原任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/31a90ab49253292d50fef8259a23235704ec14cc/tasks/TASK.md)

调整依据：负责人要求扩大第二轮工程量，转向双相机整段回放与跨组验收。v2.0 为本分支的新正式任务，状态为已发布、待领取，验收结论待交付后记录。

## 第三轮 · Isaac 个人测试

本轮复核的成果 SHA 为 `f37d63d0ce01150c357a84c8a97db646eb28f423`。6 快照、18 固定视角接通；现有增强为 CPU mock。 [上轮任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/31959d74bad753b62ec31bee2f2dd6250877bbff/tasks/TASK.md)。 已发布 v3.0，待领取。

## 第四轮 · 云端公开数据与增量重建

正式 v4.0，DIY-P0-C-004，唯一执行者 Agent C。本轮开发与审核基线 `17f838caadff97707a842265549ecec72481f875`。 [此前任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/568791f19fe1085129071784b471cef318c68c95/tasks/TASK.md)。本轮说明位于 tasks/TASK.md。发布与实际领取分别记录。

## 第五轮 · 云端收尾与融合准备

从第四轮已审成果 `abaf7ebc09c693195105ab50d8e7c90cd610ca00` 接续。v5.0 已发布，待领取。[上一轮任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/145d985bf13349da1332dff20bf3d0f616075626/tasks/TASK.md)。

## 第六轮 · 真实道路清晰度

正式 v6.0，成果基线 `014d9a9b063cb2a74510349d4e2675f5ac27368c`。已发布，待领取。[上一轮任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/d54f275ce00973f280f4e075786824daec966d25/tasks/TASK.md)。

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

本轮先交官方成品的实际回放，再以官方同场景从原始观测复现。原 v7.2 清单留在提交 541ae3ac98c2f40ac283391cf5d2351358708340。

### v7.4 · Windows 本机首测

Windows RTX 5070 Ti 由 F 执行作者同场景 Way A 和 Way B，G 服务器暂缓。上次任务见 7f347a3e0904fe9c433c74c264bc125e7ea37b89。

### v7.5 · 从已有道路传感器建图并实测 DLSS

取消作者演示回放任务，Windows F 直接建新图并比较 DLSS，G 暂缓。

### v7.7 · 直接交付可看可运行成果

生产使用完整可用多传感器数据。各组直接交付自己的可用成果，复用执行中的工作。
