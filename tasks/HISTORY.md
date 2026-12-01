# Agent B 任务历史

| 版本 | 任务 | 调整原因 | 验收结论 |
|---|---|---|---|
| v1.0 | DIY-P0-B-001 · 车辆观测与自定义相机 Rig 适配 | 负责人确定 DIY 原版优先，旧成果保存在原仓固定提交 | 正式发布；待执行者领取，尚未验收 |

12 项 CPU 测试已复验。复用标定、时序筛选、RGB-D/LiDAR 测试和合成源数据；原 StreetNVS 视频编码退居可选。旧 schema 只接受米，无法读取 D 的毫米深度，结果时钟与 C/D/E 不一致。 [旧实现](https://github.com/tsihaolan-bit/Challenger_localVLM/tree/bc3be80510dbdc7de5f8258ca005e6766d3e54e9/nvs/sensors) · [旧结果与原始证据](https://github.com/tsihaolan-bit/Challenger_localVLM/blob/bc3be80510dbdc7de5f8258ca005e6766d3e54e9/reports/NVS-B/RESULT.md)

首版全文保存在本分支首次任务提交的 `tasks/TASK.md`。查看任一旧版可使用 `git log --follow -- tasks/TASK.md` 和 `git show <任务提交>:tasks/TASK.md`。后续发布在本分支追加提交和历史行，保留旧提交；验收结论记录所审成果 SHA。
