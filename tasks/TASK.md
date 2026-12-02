# E · 把已跑通 SR 的地图做成清楚、连续的跟车回放

正式 v7.9，唯一执行者 Agent E。任务分支 taskE，成果分支 exec/diy-e-viewer。开发与审核基线 `77ef8577551aafff98ece7505a8d54e1e36a2731`。仅可写 cfsd/viewer/ 和 reports/DIY-E/round7/。

接续 E 的 82e0982 与 F 的 e251306。F 的 srq51.json 已记录 KITTI 地图上独立 DLSS SR Quality 从 853×480 输出至 1280×720，已有素材按 15 Hz 回放。直接复用这套可运行渲染路径。Viewer 按窗口实际像素输出，按原始时间戳正常速度连续播放，在跟车与小角度侧后方平滑移动，保持当前时刻的车辆层同步。若切镜出现拖影，修该路径的运动向量或历史重置。给 F 一个打开现有场景或 D 后续导出场景的入口，可切换原生和 SR Quality。优先处理当前地图，独立于 D 的训练进度。

使用独立任务仓、原授权目录和成果分支。原项目及共享环境保护要求继续有效。

## 本轮追加 · 修复当前 KITTI 成片

接续 9a5eab5 正常速度回放，修同一路段运动时的闪烁及屏幕空间残影。参考 rv/compose/temporal_stab.py 的 warp、blend：静态背景按深度和位姿重投影，车辆运动用同一对象前后姿态；检查显露区域和切镜时历史失效处理。直接把正确的每像素运动、深度和历史重置接入已工作的原生 Vulkan/DLSS SR 路径，避免在 SR 前后重复累积历史。几何修正后仍有孔边飞点时，参考 rv/compose/cleanup.py 的 clean_render 按覆盖率处理并保护动态前景。保留正常速度播放，交 F 原有启动入口可用的实现。

固定上游 https://github.com/niconielsen32/open-reality-view/tree/cc9fc1d8308c6a20b905f36d86b42f77a170573f ，复用部分保留许可及署名。各组继续在原独立目录交付。
