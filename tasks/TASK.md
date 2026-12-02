# DIY-P0-B-007 · 多传感器成图与可用产品

正式 v7.7，唯一执行者 Agent B。任务分支 taskB，成果分支 exec/diy-b-sensors。开发与审核基线 `38f209164a8915bd48eae9975c00770b5e985218`。仅可写 cfsd/sensors/ 和 reports/DIY-B/round7/，本轮交付入口 reports/DIY-B/round7/RESULT.md。

立即交 KITTI 0009 完整多相机 rig 生成命令或可用数据包，并附一次实际同步多视角预览（四相机和投影激光）。生成和提供所有共同可用的曝光，使用原生实际时间戳、各自标定及 OXTS 位姿，保留 Velodyne 扫描。CAM02、CAM03 彩色均供成图；CAM00、CAM01 灰度供几何、深度或亮度。旧单左相机训练清单只作目录格式参考。现有缓存直接利用，避免重新下整套数据。直接把入口发在本组 round7 目录给 F/D 消费。

唯一共同交付目标是在已找到的 KITTI 0009 道路上看到原版 DIY 多传感器成图和 Windows 5070 Ti 上实际 DLSS 显示。使用可用的共同时间窗（该小片段是 51 组载荷），取消为评测扣留整路右相机和每第五帧的旧要求。结合全部可利用观测按物理含义正确使用，不把灰度当彩色、不向路面写入运动前车的旧位置。数据源 https://github.com/aziz-hamadi/3D-scene-reconstruction-using-camera-Lidar-with-KITTI-dataset/tree/00bc059cab648642c9862d2070f3069460d6c45e/KITTI_SAMPLE/RAW/2011_09_26 。复用干净上游 f85a15bfb09632c1699358f60fde584cc8795bbe 和各组已有资产。只交本组实物、打开方式和有实际影响的限制。相机输入身份、可打开性、真实 DLSS 启用状态随正常运行记录；取消单独检测轮、专门录官方 Demo、重复跑分和等待逐级签收。G 继续暂缓。原项目保护、许可与各自写入范围仍有效，完整 Git diff、删除、越权、合并、共享环境和冻结底座由负责人验收。
