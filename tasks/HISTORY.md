# Agent E 任务历史

| 版本 | 任务 | 调整原因 | 验收结论 |
|---|---|---|---|
| v1.0 | DIY-P0-E-001 · 原版 3D Viewer 与高时延观察 | 负责人确定 DIY 原版优先，旧成果保存在原仓固定提交 | 正式发布；待执行者领取，尚未验收 |

原交付 Python 6 项、Node 10 项和 Chromium 场景已复验。复用异步请求、快照缓存、乱序丢弃、断连状态和模拟链路测试。旧媒体读取只接收图片遮罩，A 输出视频遮罩，且完成时钟键与 B 不同。 [旧实现](https://github.com/tsihaolan-bit/Challenger_localVLM/tree/81ef396808d1e64e6da3e4cce1fd95c9b4fa211f/nvs/demo) · [旧结果与原始证据](https://github.com/tsihaolan-bit/Challenger_localVLM/blob/81ef396808d1e64e6da3e4cce1fd95c9b4fa211f/reports/NVS-E/RESULT.md)

首版全文保存在本分支首次任务提交的 `tasks/TASK.md`。查看任一旧版可使用 `git log --follow -- tasks/TASK.md` 和 `git show <任务提交>:tasks/TASK.md`。后续发布在本分支追加提交和历史行，保留旧提交；验收结论记录所审成果 SHA。

## v2.0 · DIY-P0-E-002 · 多相机历史回放台、弱网交互与可选增强图层

上一轮复核（成果 `e3e72fd1588686847143d99f2f678becc3eddbb4`）：浏览器弱网、B→D→E 合成回放已复验。左相机帧有两次标成前视；rosbag/isaac/waymo 来源在入口被拒绝；两种入口的地图原点不一致。 [v1.0 原任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/2ad207249aecc1189b1880ecd098b1598db38548/tasks/TASK.md)

调整依据：负责人要求扩大第二轮工程量，转向双相机整段回放与跨组验收。v2.0 为本分支的新正式任务，状态为已发布、待领取，验收结论待交付后记录。

## 第三轮 · Isaac 个人测试

本轮复核的成果 SHA 为 `b797bfd8e08373e26faa070785b87334623347b7`。合成记录的原片和历史几何可读，Isaac 来源字段的协议测试还需真实录包。 [上轮任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/59cee583c39460ca79cb0ae8ce848b682fb5195e/tasks/TASK.md)。 已发布 v3.0，待领取。

## 第四轮 · 云端公开数据与增量重建

正式 v4.0，DIY-P0-E-004，唯一执行者 Agent E。本轮开发与审核基线 `2976b6f0720a0dbc564e8f1f6139c49e179834f7`。 [此前任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/d01442f415bb9763325c06d8535fe59bf5227397/tasks/TASK.md)。本轮说明位于 tasks/TASK.md。发布与实际领取分别记录。

## 第五轮 · 云端收尾与融合准备

从第四轮已审成果 `b19029725b3a0c3c709e3e1d78a78445ecbbf616` 接续。v5.0 已发布，待领取。[上一轮任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/862e48756d7ab95f6a88c782d6da9b135b179ee4/tasks/TASK.md)。

## v5.1 · 单向高延时对照

追加 0 与 2,000 ms 单向链路模拟和对应验收，保留第五轮进度。

## 第六轮 · 真实道路清晰度

正式 v6.0，成果基线 `5a56f957273922d3e5ea8e4bce3e8a9b521df60e`。已发布，待领取。[上一轮任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/b0d58f572fd14a33d901437fa571cc12cb7cf84f/tasks/TASK.md)。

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

本轮先交官方成品的实际回放，再以官方同场景从原始观测复现。原 v7.2 清单留在提交 9079d8975c71d278460329d655c1666706f411e9。

### v7.4 · Windows 本机首测

Windows RTX 5070 Ti 由 F 执行作者同场景 Way A 和 Way B，G 服务器暂缓。上次任务见 f311a3ea19a7747fc41f1606ef089fe0b694123b。

### v7.5 · 从已有道路传感器建图并实测 DLSS

取消作者演示回放任务，Windows F 直接建新图并比较 DLSS，G 暂缓。

### v7.6 · 分开验收原版自建地图与 DLSS

整理现有输入，区分缓存冒烟与作者质量路径。D 支持原版建图，E 准备原生显示接入，F 负责本机实测和首图。沿用当前基线与授权目录。

### v7.7 · 直接交付可看可运行成果

生产使用完整可用多传感器数据。各组直接交付自己的可用成果，复用执行中的工作。
