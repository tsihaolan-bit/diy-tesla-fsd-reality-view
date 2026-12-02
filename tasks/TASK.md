# DIY-P0-F-007 · 多传感器成图与可用产品

正式 v7.7，唯一执行者 Agent F，首测设备为用户 Windows 电脑上的 RTX 5070 Ti。任务分支 taskF，成果分支 exec/diy-f-neural-graphics，远端审核基线 `06aef9770cc106b33885f17afbbfb66363abfe7d`。先登记本机分支、HEAD 和已有工作，必要时用独立检出保留现场。本轮报告 reports/DIY-F/round7/RESULT.md；本人授权目录为 cfsd/neural-graphics/ 与 reports/DIY-F/round7/。

按用户已经发给你的任务接续，在 Windows RTX 5070 Ti 端到端产出 KITTI 0009 多传感器自建场景。优先用 B 的多相机 rig，若尚未送达，直接用固定镜像的原始四路相机、各自标定、时间戳、Velodyne 和 OXTS 组装原生 rig；不以旧左相机清单限制可用输入。两路彩色用于外观，灰度两路用于支持的几何/深度或亮度环节，避免无色像素冲淡彩色外观；用实测激光约束几何或关联深度。按实际可用情况说明最终用到哪些数据。用原版 DIY 做动静分流、融合、训练和导出。复用 E 已交的 native 项目实现同图 DLSS SR；如有真阻塞，仍交已制成的最佳场景及可打开的入口。一次运行顺手保存普通渲染与真 DLSS 的同镜头画面，首个可用场景可立即交，但继续做到端到端结果，无需等待审阅。已开始的本机工作保留复用。

唯一共同交付目标是在已找到的 KITTI 0009 道路上看到原版 DIY 多传感器成图和 Windows 5070 Ti 上实际 DLSS 显示。使用可用的共同时间窗（该小片段是 51 组载荷），取消为评测扣留整路右相机和每第五帧的旧要求。结合全部可利用观测按物理含义正确使用，不把灰度当彩色、不向路面写入运动前车的旧位置。数据源 https://github.com/aziz-hamadi/3D-scene-reconstruction-using-camera-Lidar-with-KITTI-dataset/tree/00bc059cab648642c9862d2070f3069460d6c45e/KITTI_SAMPLE/RAW/2011_09_26 。复用干净上游 f85a15bfb09632c1699358f60fde584cc8795bbe 和各组已有资产。只交本组实物、打开方式和有实际影响的限制。相机输入身份、可打开性、真实 DLSS 启用状态随正常运行记录；取消单独检测轮、专门录官方 Demo、重复跑分和等待逐级签收。G 继续暂缓。原项目保护、许可与各自写入范围仍有效，完整 Git diff、删除、越权、合并、共享环境和冻结底座由负责人验收。
