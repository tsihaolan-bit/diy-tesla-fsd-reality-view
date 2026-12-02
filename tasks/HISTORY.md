# Agent B 任务历史

| 版本 | 任务 | 调整原因 | 验收结论 |
|---|---|---|---|
| v1.0 | DIY-P0-B-001 · 车辆观测与自定义相机 Rig 适配 | 负责人确定 DIY 原版优先，旧成果保存在原仓固定提交 | 正式发布；待执行者领取，尚未验收 |

12 项 CPU 测试已复验。复用标定、时序筛选、RGB-D/LiDAR 测试和合成源数据；原 StreetNVS 视频编码退居可选。旧 schema 只接受米，无法读取 D 的毫米深度，结果时钟与 C/D/E 不一致。 [旧实现](https://github.com/tsihaolan-bit/Challenger_localVLM/tree/bc3be80510dbdc7de5f8258ca005e6766d3e54e9/nvs/sensors) · [旧结果与原始证据](https://github.com/tsihaolan-bit/Challenger_localVLM/blob/bc3be80510dbdc7de5f8258ca005e6766d3e54e9/reports/NVS-B/RESULT.md)

首版全文保存在本分支首次任务提交的 `tasks/TASK.md`。查看任一旧版可使用 `git log --follow -- tasks/TASK.md` 和 `git show <任务提交>:tasks/TASK.md`。后续发布在本分支追加提交和历史行，保留旧提交；验收结论记录所审成果 SHA。

## v2.0 · DIY-P0-B-002 · 可回放的双相机采集包与同步准入

上一轮复核（成果 `53a8dea4ff63d9538ea22c1a03e803792a5731b9`）：双相机正常样例有两个同步帧组；33 ms 错时仍可校验成功，实际原版 master 帧组为零。已有标定、米制转换与精确时钟可复用。 [v1.0 原任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/3e24e629914138e29f1384194f7ffb939293d668/tasks/TASK.md)

调整依据：负责人要求扩大第二轮工程量，转向双相机整段回放与跨组验收。v2.0 为本分支的新正式任务，状态为已发布、待领取，验收结论待交付后记录。

## 第三轮 · Isaac 个人测试

本轮复核的成果 SHA 为 `22defd75b53ae9251b6a07d4a6e7f05f394b2a16`。30 秒记录有 593 次曝光，293 个同步组，缺前相机 7 次。ROS 离线回环仅覆盖测试包。 [上轮任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/83dd56f44c75ed7c136952912a00be474972b8b3/tasks/TASK.md)。 已发布 v3.0，待领取。

## 第四轮 · 云端公开数据与增量重建

正式 v4.0，DIY-P0-B-004，唯一执行者 Agent B。本轮开发与审核基线 `b256848ae462e9924ffaca8363f22aff8759d51a`。 [此前任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/073d19070ceb23b87b507da9173b09758fc4f9a8/tasks/TASK.md)。本轮说明位于 tasks/TASK.md。发布与实际领取分别记录。

## 第五轮 · 云端收尾与融合准备

从第四轮已审成果 `3c2353bb67bbac948759522b62a7aa6044884ce1` 接续。v5.0 已发布，待领取。[上一轮任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/4bcc87769bec2752ae582447bec40e9e0b6f67ea/tasks/TASK.md)。

## v5.1 · 单向高延时对照

追加 0 与 2,000 ms 单向链路模拟和对应验收，保留第五轮进度。

## 第六轮 · 真实道路清晰度

正式 v6.0，成果基线 `4fe71096327a4c613ed6460466fa4350dc14d343`。已发布，待领取。[上一轮任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/70c87473890360d44ba7f37736dee2973546a6dc/tasks/TASK.md)。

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

本轮先交官方成品的实际回放，再以官方同场景从原始观测复现。原 v7.2 清单留在提交 cf73d397e964249c7fd20fcd4de1f4006e70d9a5。

### v7.4 · Windows 本机首测

Windows RTX 5070 Ti 由 F 执行作者同场景 Way A 和 Way B，G 服务器暂缓。上次任务见 42043228237f384494092079b8f0d61b6569a172。

### v7.5 · 从已有道路传感器建图并实测 DLSS

取消作者演示回放任务，Windows F 直接建新图并比较 DLSS，G 暂缓。

### v7.7 · 直接交付可看可运行成果

生产使用完整可用多传感器数据。各组直接交付自己的可用成果，复用执行中的工作。
