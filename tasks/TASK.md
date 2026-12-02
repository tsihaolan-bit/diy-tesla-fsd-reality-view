# DIY-P0-C-007 · 多传感器成图与可用产品

正式 v7.7，唯一执行者 Agent C。任务分支 taskC，成果分支 exec/diy-c-enhance。开发与审核基线 `44acab85635c0da78707476ea033e10ffefb8a13`。仅可写 cfsd/enhance/ 和 reports/DIY-C/round7/，本轮交付入口 reports/DIY-C/round7/RESULT.md。

把已有运动前景分层成果做成可看的动态车辆回放：当前时刻车辆合回静态背景，在同一个侧视镜头连续播放，直接交可打开场景或前后对照短片。复用已有 04 成品，优先衔接本轮 0009。不得用手工框样例冒充通用追踪；如实标明范围即可。停止新增留出评测；CAM03 现在进入制作输入，画质参考可用同步原片。

唯一共同交付目标是在已找到的 KITTI 0009 道路上看到原版 DIY 多传感器成图和 Windows 5070 Ti 上实际 DLSS 显示。使用可用的共同时间窗（该小片段是 51 组载荷），取消为评测扣留整路右相机和每第五帧的旧要求。结合全部可利用观测按物理含义正确使用，不把灰度当彩色、不向路面写入运动前车的旧位置。数据源 https://github.com/aziz-hamadi/3D-scene-reconstruction-using-camera-Lidar-with-KITTI-dataset/tree/00bc059cab648642c9862d2070f3069460d6c45e/KITTI_SAMPLE/RAW/2011_09_26 。复用干净上游 f85a15bfb09632c1699358f60fde584cc8795bbe 和各组已有资产。只交本组实物、打开方式和有实际影响的限制。相机输入身份、可打开性、真实 DLSS 启用状态随正常运行记录；取消单独检测轮、专门录官方 Demo、重复跑分和等待逐级签收。G 继续暂缓。原项目保护、许可与各自写入范围仍有效，完整 Git diff、删除、越权、合并、共享环境和冻结底座由负责人验收。
