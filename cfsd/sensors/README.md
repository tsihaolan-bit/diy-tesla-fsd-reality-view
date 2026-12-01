# DIY 传感器 Rig 与交换格式

适配器将已标定的历史 RGB、注册深度和空间 LiDAR 转成原版 `rv.sources.load_rig` 可读的 `rig.json`。采集时间、绝对位姿、深度、点云和有效区各有独立的旁路文件。真实车辆的外参由采集方提供。

## 复现与交接

在仓库根目录运行。需要 Python 3.11+、NumPy、Pillow。视频掩码还需要 FFmpeg 和 ffprobe。此模块可在纯 CPU 环境运行。

```bash
work=$(mktemp -d)
python -m venv "$work/venv"
. "$work/venv/bin/activate"
python -m pip install -r cfsd/sensors/requirements.txt
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=
for mode in single multi; do
  python -m cfsd.sensors fixture --mode "$mode" --output "$work/$mode-input"
  python -m cfsd.sensors build --manifest "$work/$mode-input/capture.json" \
    --calibration "$work/$mode-input/calibration.json" --output "$work/$mode-rig"
  python -m cfsd.sensors validate-capture --data "$work/$mode-rig" --load-rig
done
python -m unittest discover -s cfsd/sensors/tests -v
```

`single` 有两张单相机 RGB，缺深度和 LiDAR。`multi` 使用自定义 `front-wide`、`offset-left` 两个机位，共四张 RGB 与毫米深度，曝光先后相差 7 ms。合成标定含非单位旋转和平移。样例使用超过 JavaScript 安全整数范围的精确纳秒。同步阈值用 `build --max-skew-ns` 设置，默认 50,000,000 ns。

### 给 D

从任一有可用几何的 B 产物取得 `observations.json` 及同目录资源。用本轮 D 入口生成快照和回放文件。

```bash
PYTHONPATH="$DIY_D_CHECKOUT:$PWD" python -m cfsd.geometry build "$work/multi-rig/observations.json" "$work/d-build"
PYTHONPATH="$DIY_D_CHECKOUT:$PWD" python -m cfsd.geometry export "$work/d-build" "$work/d-web"
python -m cfsd.sensors.check_legacy --d "$OLD_D_CHECKOUT" --diy-d "$DIY_D_CHECKOUT" \
  --data "$work/multi-rig" --answer "$work/multi-input/known_point.json"
```

本轮 D 的 `diy-d-rig/1` 入口通过实际 LiDAR ID 和标定表解析局部点。其消费函数使用 RGB 时刻的车体位姿。异步 LiDAR 位姿若与这一位置不一致，`observations.json` 会在 `omitted_sensors` 报出该条，采样姿态和点云仍存在 `lidar.json`。单条 RGB 曝光默认独立成批。

旧 D 使用 `scene_manifest.json`，接受 Python 精确整数纳秒和兼容字面值 `lidar`。适配同时转换 XYZ 和外参，实际传感器 ID 留在规范 sidecar 中。两代 D 都测试同一已知点。新 D 将整数中心 K 恢复到内部半像素坐标后反投影。

### 给 E

播放读取原版 `rig.json` 或 D 的 `timeline.json`。在 `snapshot.json` 按 `camera_id + rig_index` 查源帧 ID、精确纳秒和车体源位姿。规范结果读取 `view_result.json` v1.0。按 `observed_masks.frames[].frame_index` 选支持掩码，按 `presentation_time_ns` 读取对应的相对播放时间。精确纳秒保留为十进制字符串，JavaScript 用 `BigInt(value)` 求差和比较。

## 采集合同

`capture.json` v1.0 与 `calibration.json` 示例由 fixture 命令输出。采集场景需要 `scene_id`、`snapshot_id`、`source`、`map_frame`、`units: "m"`、`clock_domain`、`observation_cutoff_ns` 与 `frames[]`。支持 `synthetic|isaac|rosbag|waymo`。声明 `pixel_center: "integer"|"half_integer"`。每帧提供源帧 ID、相机 ID、RGB 曝光时间、RGB 路径、K、尺寸，以及曝光的 `T_world_ego` 或 `T_world_camera`。两种位姿并存时验证与标定一致。只给相机位姿时使用 `T_world_camera @ inv(T_ego_cam)` 求车体位姿，并记录其来源。

标定声明 `input_profile`、相同 `world_frame`、`world_axes: flu|rdf`、`camera_order` 和每个相机的 `calibration_id`、`T_ego_cam`。矩阵为行主序右手刚体变换，按列向量作用。相机局部轴为 OpenCV 右/下/前（RDF），车体为前/左/上（FLU）。合成标定声明 `provenance: synthetic_fixture`。现实采集必须明确登记已测外参 `provenance: measured`。

| 文件 | 字段与单位 |
|---|---|
| `rig.json` | 原版 `cams[id] = {K,size,T_ego_cam}` 与 `frames[id] = [[t,path,T_world_ego], ...]`。K 使用整数像素中心，半像素来源的主点减 0.5。相对秒自所有相机最早 RGB 曝光起算。 |
| `snapshot.json` | 采集时钟、截止时间与最后采样，`time_origin_ns`、`T_flu_source_world`、`translation_origin_m`。记录相机顺序、绝对源位姿、每个传感器采样时刻及新鲜度。空间原点取 master 首帧的 FLU 世界平移。 |
| `depth.json` | 源帧、采样时刻与有符号时间差、源单位与哨兵、注册深度。支持 m/mm 二维 NPY 或灰度 PNG，规范深度为米制 NPY、光轴 Z，非正、非有限及数值哨兵转零。 |
| `lidar.json` | 实际传感器与标定 ID、原始与规范轴、列名、采样时刻、原始和转换后的外参与姿态。支持 XYZ、成套 RGB、归一化 intensity、0/1 beam_hit，过滤非有限 XYZ 和无命中射线。 |
| `validity.json` | 对齐到每个源 RGB 的有效区。PNG 为 0/255，白色有效。未提供 RGB mask 时为 null。显式无效的 RGB 像素对应深度清零。 |
| `observations.json` | 本轮 D 兼容桥。rig 已经减过空间原点，故此处 `world_origin_m` 为零。 |
| `scene_manifest.json` | 旧 D 的固定视角兼容桥，仅用于 Python 消费。精确纳秒仍以 `snapshot.json` 为跨语言交换入口。 |

新深度帧声明自身采集时间及 `depth_registration: "rgb_aligned_optical_z"`。LiDAR 声明局部轴、`T_ego_sensor`、采样时刻和位姿。异步点云可给 `T_world_lidar` 或 `T_world_ego_at_lidar`。两者并存时验证外参关系。旧字面值 `lidar` 仅在有显式 `legacy_lidar_sensor_id` 或帧内实际 ID 时可解释。截止与时间偏差在读文件前过滤，原因记录在 sidecar。资源路径必须留在输入 JSON 目录内。

绝对位姿可在 sidecar 逐帧读取，也可将 rig 局部平移加 `translation_origin_m`，再左乘 `inv(T_flu_source_world)`。若调用 loader 时选择子集，它会重新归零。恢复前先加回子集的首相机平移与最早相对时间。精确纳秒始终查表，浮点相对秒用于播放。

ROS/Isaac 的采集端需确认共享时钟、曝光 TF、内外参、注册光轴深度及点云逐点去畸变。可参考现有的 `/odom`、带帧头的 RGB 与 PointCloud2。合成样例标为 `historical`。现实输入须有独立确认时刻才可标 `current_confirmed`。AI 修复及补全不继承该确认。

## 结果映射

```bash
python -m cfsd.sensors normalize-result --result /path/to/legacy/view_result.json \
  --snapshot "$work/multi-rig/snapshot.json" --output "$work/result"
python -m cfsd.sensors validate-result --result "$work/result/view_result.json" \
  --snapshot "$work/multi-rig/snapshot.json"
python -m cfsd.sensors validate-c-view --view /path/to/DIY-C/sample/view.json
```

- 采集时钟兼容 `observation_clock_domain` 或 `clock_domain`，必须等于快照中的值。完成时钟兼容 `completion_clock_domain`（A、C）、`completed_at_clock_domain`（D、E）和旧 B 的 `completed_clock_domain`。`unix`、`unix_utc`、`unix_epoch_ns` 统一为 `unix_epoch_ns`。冲突、含义未知和不在对应源帧的时间均拒绝。旧 E 无完成时间的 fixture 保留双 null。
- A 的错误对象保留 `code,message`，原日志尾部留在 A 的报告。旧 D 文本错误映射为 `legacy_error`。快照有多个候选源帧且旧结果未声明时，须提供可靠的 `--source-frame` 或生产者提供的带时间帧列表。
- 原始观测、几何重建、AI 修复、AI 补全、合成 fixture 分别标注。生成结果须声明 `ai_repair` 或 `ai_completion`。本轮 C 的 `view.json` 可同时含两种 AI 像素，`validate-c-view` 检查来源、时钟和两张掩码。缺统一请求关联的复合产物需保留原记录交给 E。
- 旧 `observed_mask_path` 表示白色有观测支持。单 RGB 用一张二值 PNG。视频支持掩码与结果 MP4 须逐帧对齐尺寸、帧数、相对 PTS。明确是灰度的视频以 128 为阈值转成逐帧 0/255 PNG。未知极性、彩色 mask 或多帧视频仅配一张 PNG 会报错。
- StreetNVS 条件视频可沿用旧模块，DIY 播放入口直接用 RGB 和标定。已固定的旧 B、D 合成样例分别用 `legacy-calibration --profile legacy-b|legacy-d` 生成合成标定。

固定提交、软件版本、验收证据及跨组命令见 [RESULT.md](../../reports/DIY-B/RESULT.md)。第三方记录见 [NOTICE](NOTICE)。

## 第二轮录制入口

[第二轮目录序列、同步准入与离线 ROS 2 bag](ROUND2.md) · [共同录制及哈希](../../reports/DIY-B/round2/HANDOFF.md)

## 第三轮 Isaac 入口

[个人 ROS 2 录制、目录及 bag 离线转换](ROUND3.md) · [首批交接](../../reports/DIY-B/round3/HANDOFF.md)
