# DIY-P0-D-007 · 多传感器成图与可用产品

正式 v7.7，唯一执行者 Agent D。任务分支 taskD，成果分支 exec/diy-d-geometry。开发与审核基线 `97ef3c48cb1cc4dd1a5719993f14bba46d936777`。仅可写 cfsd/geometry/ 和 reports/DIY-D/round7/，本轮交付入口 reports/DIY-D/round7/RESULT.md。

交云端能做出的最好多传感器 KITTI 0009 可加载几何包。复用原版 DIY、左右彩色图、标定/位姿、实测激光及可用灰度几何观测；沿用已有 6865c3d 成果，先把运动前景和路面、墙面做好。交导出的静态/动态场景和入口，重点交 F 可用的多相机训练配置。云端做 CPU 可用部分，唯一 GPU 训练交 F 原地运行，避免重复执行。

唯一共同交付目标是在已找到的 KITTI 0009 道路上看到原版 DIY 多传感器成图和 Windows 5070 Ti 上实际 DLSS 显示。使用可用的共同时间窗（该小片段是 51 组载荷），取消为评测扣留整路右相机和每第五帧的旧要求。结合全部可利用观测按物理含义正确使用，不把灰度当彩色、不向路面写入运动前车的旧位置。数据源 https://github.com/aziz-hamadi/3D-scene-reconstruction-using-camera-Lidar-with-KITTI-dataset/tree/00bc059cab648642c9862d2070f3069460d6c45e/KITTI_SAMPLE/RAW/2011_09_26 。复用干净上游 f85a15bfb09632c1699358f60fde584cc8795bbe 和各组已有资产。只交本组实物、打开方式和有实际影响的限制。相机输入身份、可打开性、真实 DLSS 启用状态随正常运行记录；取消单独检测轮、专门录官方 Demo、重复跑分和等待逐级签收。G 继续暂缓。原项目保护、许可与各自写入范围仍有效，完整 Git diff、删除、越权、合并、共享环境和冻结底座由负责人验收。
