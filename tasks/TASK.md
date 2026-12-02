# DIY-P0-E-007 · 多传感器成图与可用产品

正式 v7.7，唯一执行者 Agent E。任务分支 taskE，成果分支 exec/diy-e-viewer。开发与审核基线 `77ef8577551aafff98ece7505a8d54e1e36a2731`。仅可写 cfsd/viewer/ 和 reports/DIY-E/round7/，本轮交付入口 reports/DIY-E/round7/RESULT.md。

从 c2d4b4f 的 native/HANDOFF 和原生项目继续，交一个 F 能直接启动的同地图原生显示入口，提供原生与 DLSS SR 开关或两条现成启动命令。默认读本轮地图，保留车辆层、相机路径与实时交互。复用官方 SDK，云端完成能运行的部分，GPU 实际显示由 F 一次完成。明确真实 SR 执行状态，交应用而非方案清单。

唯一共同交付目标是在已找到的 KITTI 0009 道路上看到原版 DIY 多传感器成图和 Windows 5070 Ti 上实际 DLSS 显示。使用可用的共同时间窗（该小片段是 51 组载荷），取消为评测扣留整路右相机和每第五帧的旧要求。结合全部可利用观测按物理含义正确使用，不把灰度当彩色、不向路面写入运动前车的旧位置。数据源 https://github.com/aziz-hamadi/3D-scene-reconstruction-using-camera-Lidar-with-KITTI-dataset/tree/00bc059cab648642c9862d2070f3069460d6c45e/KITTI_SAMPLE/RAW/2011_09_26 。复用干净上游 f85a15bfb09632c1699358f60fde584cc8795bbe 和各组已有资产。只交本组实物、打开方式和有实际影响的限制。相机输入身份、可打开性、真实 DLSS 启用状态随正常运行记录；取消单独检测轮、专门录官方 Demo、重复跑分和等待逐级签收。G 继续暂缓。原项目保护、许可与各自写入范围仍有效，完整 Git diff、删除、越权、合并、共享环境和冻结底座由负责人验收。
