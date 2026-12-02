# DIY-P0-B-007 · 补齐 DIY 能直接读取的多传感器输入

正式 v7.8，唯一执行者 Agent B。任务分支 taskB，成果分支 exec/diy-b-sensors。开发与审核基线 `38f209164a8915bd48eae9975c00770b5e985218`。仅可写 cfsd/sensors/ 和 reports/DIY-B/round7/。

旧交付 c9b87e9 的训练清单只列 CAM02，CAM03 曾被留作评测。直接复用现有 KITTI 0009 输入，把左右彩色相机一起供给原版 DIY，保留各自标定、时戳和位姿，用可用灰度双目、Velodyne 与 OXTS 支持几何。成品就是能直接传给 F 现有建图命令的 rig 或生成入口。若已有等效入口，直接给路径即收工。撤销预览拼图、留出评测、统计表和独立报告。

本次调整仅适用于独立 DIY 任务仓。沿用原有分支、目录授权与项目保护要求，Challenger_localVLM 保持隔离。交付审核由负责人承担。
