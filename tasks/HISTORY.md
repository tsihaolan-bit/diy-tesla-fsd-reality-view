# Agent F 任务历史

| 版本 | 任务 | 调整原因 | 验收结论 |
|---|---|---|---|
| v1.0 | DIY-P0-F-001 · Vulkan 高斯渲染与 DLSS 可行性 | 负责人确定 DIY 原版优先，旧成果保存在原仓固定提交 | 正式发布；待执行者领取，尚未验收 |

新增专席，由负责人亲自创建。复用 D 的合成 SPZ/PLY、A 的相机轨迹以及 E 的视角定义。上游 nvpro-samples/vk_gaussian_splatting（d9253468591e03ede90ee519d81d500f444362ef）已有 PLY、SPZ 和可选 DLSS 相关实现，先核对具体版本、构建选项及许可。 [Vulkan 样例](https://github.com/nvpro-samples/vk_gaussian_splatting/tree/d9253468591e03ede90ee519d81d500f444362ef)

首版全文保存在本分支首次任务提交的 `tasks/TASK.md`。查看任一旧版可使用 `git log --follow -- tasks/TASK.md` 和 `git show <任务提交>:tasks/TASK.md`。后续发布在本分支追加提交和历史行，保留旧提交；验收结论记录所审成果 SHA。

## v2.0 · DIY-P0-F-002 · 独立场景读回、轨迹与神经图形对照工具

上一轮复核（成果 `b9c95cce795794138b7ec080677cbb859c83c4b7`）：四点 SPZ/高斯 PLY CPU 读回通过。MAINLINE 已用你的解码器核验 D 的 5860/9824 点两个实际 SPZ，最大单轴差小于 0.98 mm。Vulkan 原生显示、RR 性能尚未实测。 [v1.0 原任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/1a17b9805c41a6d72c6593902de4084628de38c1/tasks/TASK.md)

调整依据：负责人要求扩大第二轮工程量，转向双相机整段回放与跨组验收。v2.0 为本分支的新正式任务，状态为已发布、待领取，验收结论待交付后记录。

## 第三轮 · Isaac 个人测试

本轮复核的成果 SHA 为 `8a61201396becbf151a2fed089e5a15d12f7ec25`。第二轮当前只有阶段成果，缺正式 RESULT.md。请先在原成果分支完成 v2.0 交付。 [上轮任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/7eee4cecbcf96727674ec23999d74b7123ee470c/tasks/TASK.md)。 维持 v2.0 为当前任务，第三轮暂列 tasks/NEXT.md。

## 第四轮 · 云端公开数据与增量重建

正式 v4.0，DIY-P0-F-004，唯一执行者 Agent F。本轮开发与审核基线 `06aef9770cc106b33885f17afbbfb66363abfe7d`。 [此前任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/1032788d4b6ed8b41866e41e4e89a5cba517c827/tasks/TASK.md)。本轮说明位于 tasks/TASK.md。发布与实际领取分别记录。

## v4.1 · F 本机执行

负责人确认 F 是其个人电脑上的 Agent。F 在本机做 CPU 复核，与云端 A–E 按固定 SHA 及产物哈希交接；此次修订仅更正部署与交接说明。

### v7.4 · Windows 本机首测

Windows RTX 5070 Ti 由 F 执行作者同场景 Way A 和 Way B，G 服务器暂缓。上次任务见 d12884b5b0406e222d83f8772e0a9165c33589fb。

### v7.5 · 从已有道路传感器建图并实测 DLSS

取消作者演示回放任务，Windows F 直接建新图并比较 DLSS，G 暂缓。

### v7.6 · 分开验收原版自建地图与 DLSS

整理现有输入，区分缓存冒烟与作者质量路径。D 支持原版建图，E 准备原生显示接入，F 负责本机实测和首图。沿用当前基线与授权目录。

### v7.7 · 直接交付可看可运行成果

生产使用完整可用多传感器数据。各组直接交付自己的可用成果，复用执行中的工作。
