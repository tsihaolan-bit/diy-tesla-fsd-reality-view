# 个人电脑 Isaac 测试交接

本轮云端已验证 CPU 工具和真实 ROS 2 SQLite 序列化的合成协议。以下项目要在个人设备上的 Isaac 环境运行，测试数据由负责人授权。

| 项目 | 操作与判定 | 留证位置 |
| --- | --- | --- |
| 采集和 ROS 2 Bridge | 使用同一条仿真路线录约 30 个源秒，保留第一个 5 秒前缀可重跑性。核对前向 RGB-D、CameraInfo、`/clock`、动态位姿和静态相机外参。记录实际分辨率与发布频率，区分模拟真值和模拟里程计。检查光轴 Z 与射线距离、米与毫米、相机轴和 RGB/深度注册。 | B 的 `config.json`、`recording.json`、`recorder.log`、`ros2 bag info` 和 bag SHA。 |
| 运行和时钟 | 在 CPU 上用 A 的 `--sample ros --authorized-isaac --bag-seconds 30 --algorithm live --pace source`，再以 `--sample episode` 重放转换结果。复核录制起止、源模拟时长、原包读取转换与离线生成分别记录。没有可信跨机映射时 `capture_wall_to_host_offset_ns` 保持空。 | `episode/episode.json`、`b_bag_convert.log`、`demo.json`、`stages.csv`。 |
| 首屏和流式追平 | 在同台电脑观测 E 等待态、D 首块、E 实际首绘、末批到达、最终快照及切侧视。检查 `first_pixels_from_first_chunk` 与 `first_pixels_before_last_input`，确认二者为真。暂停在历史时刻，确认后续 D 发布未跳动历史画面，恢复到最终快照。 | `result.json` 中 `first_geometry`、`first_valid_pixels`、`last_input`、`final_interaction_event` 和 `last_input_to_catchup_ms`。 |
| 画质与坐标 | 核对前向原片的 ID 和曝光，确认 D 截止不超回放时刻。用授权的近处障碍物或已知尺度走查坐标、深度尺度、跟随与侧视的遮挡及转弯残影。侧相机留出给独立评测时，从 B 的 `evaluation/` 分发，仅用前向观测建图。 | `result.json` 的原片 RGBA 哈希、D 发布记录与操作视频。留出评测单独保存。 |

个人采集入口和 ROS 2 话题清单见 B 第三轮交接。上传或交接位置按现有授权，只提供录制观测、校验和与日志。 [B 个人机采集说明](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/b256848ae462e9924ffaca8363f22aff8759d51a/reports/DIY-B/round3/HANDOFF.md) · [A 复跑命令](RUN.md)
