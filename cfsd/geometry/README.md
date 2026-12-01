# 从有限观测生成 DIY 场景快照

在仓库根目录运行。运行时仅需 Python、NumPy 与 Pillow。双帧示例附有原始观测，可独立交给 C/E/F。

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
d=$(mktemp -d)
python -m cfsd.geometry build reports/DIY-D/input/observations.json "$d/build"
python -m cfsd.geometry export "$d/build" "$d/web"
python -m cfsd.geometry.fixture "$d/new-input" --truth "$d/truth"
python -m cfsd.geometry.verify "$d/build" "$d/web" "$d/truth" "$d/scores.json"
python -m unittest discover -v -s cfsd/geometry/tests
```

## 输入

`build` 接受 D 的 `diy-d-rig/1` 侧车或旧 B 已固定的 `synthetic_optical_world` v0.1 样例。前者是等待本轮 B 格式定稿期间 D 采用的示例约定。可以用 `--cutoff-ns <整数>` 提前截断，用 `--voxel 0.045` 设定体素边长，用 `--max-skew-ns 50000000` 设定传感器相对 RGB 的同步窗口。目标目录须为新路径，出错时不会发布半套文件。

- 原版 `rig.json` 的每条记录为 `[t, rgb_path, T_world_ego]`，相机字典含 `K, size, T_ego_cam`。侧车将 `camera_id + rig_index` 映射到唯一的源帧 ID，规定原点、时钟、纳秒时刻及同一采样批次的 `epoch_ns`。rig 的 t 为相对 `origin_ns` 的秒。相机外参从 OpenCV 右/下/前映射至前/左/上的车体坐标。示例： [rig](../../reports/DIY-D/input/rig.json) 与 [侧车](../../reports/DIY-D/input/observations.json)。
- 世界轴为前/左/上（FLU）、右手、米制。点和目标相机使用减去 `world_origin_m` 后的局部世界坐标。LiDAR 必须用注册的传感器 ID 查表，外参 `T_ego_lidar` 将原始 XYZ 直接映射至车体系。输入点先转世界，再投回 RGB 相机，保留最近可见且深度一致的点（深度容差 0.05 m），颜色与动态类别取自同一源像素。相机视野外的无色点暂不纳入。
- 注册深度是光轴 Z；输入为二维 PNG/NPY，以 `depth_unit=m|mm` 和原始编码的 `depth_invalid_value` 解释；非正、非有限值丢弃。相机 K 的 `pixel_center` 可声明 half_integer 或 integer。内部像素中心统一为 (u+0.5, v+0.5)，投影落在左闭右开的像素格，使用 floor。深度与 RGB 已去畸变并配准。
- 可提供 0/255 对齐的 `valid_path`、`dynamic_path`，白色分别表示允许使用、属于动态物体。缺动态标注时按静态场景处理，source.json 会标出该帧缺标注。每类资源可给 `<sensor>_timestamp_ns`；缺省按该 RGB 曝光时刻。超时或晚于 cutoff 的深度/LiDAR 独立跳过；明确提供的有效区或动态掩码若超时，则跳过整条观测。当前只接收同步窗口内且共用有效外参的采样；未做运动补偿。
- 旧 B 样例明确以光学轴定义世界，LiDAR 坐标通过其实际 `T_world_lidar` 映射。D 将整个世界左乘同一个光学系到 FLU 的刚体变换，目标相机同变换。该合成样例没有车体位姿，回放将车体定义为与前相机共原点的 FLU 帧。其他未知映射会报错；实车必须提供标定。

## 输出与回放

`build/index.json` 按截止时间列出快照；`export` 只需读取已建好的 bundle。选中快照后，向原版 Viewer 提供 `web/<快照目录>/timeline.json` 所在目录。每张时间线只含该次姿态和该次动态点，跨帧选择由外层索引管理。由此避免原版 exporter 的最近帧选择把以后的动态点分配给较早视图。代价是逐快照重复保存静态图，当前适用于有限历史小样。

| 消费方 | 文件 | 解读 |
|---|---|---|
| 原版 exporter | `build/s*/bundle/{static.npz,timeline.json,objects/current.npz,front/current.jpg}` | 静态点 xyz/rgb、每体素累计权重 w、初始 sigma；动态点仅含当次采样。T_we 为 4×4 行主序；回放 t 为相对秒。 |
| E / F | `web/s*/{static.spz,objects/f00000.spz,timeline.json,source.json}` | 原版 gzip SPZ v2，未训练，各向同性初始化。导出后的 T_we 为行主序展平 16 数。原版 timeline 的 bounds 为 1/99 分位；实际米制极值见验收记录。 |
| F | `build/s*/static.ply` | 小端二进制 PLY，float32 XYZ（米、FLU），uint8 RGB，逐点与 static.npz 对齐。 |
| C / E | `build/s*/source.json`、`views/<view>/` | 同快照的 RGB、米制 float32 Z、支持/动态/截点确认掩码。灰度掩码仅 0/255；未知区域 RGB 黑、深度 0。current 表示本批次有点投到同一像素，且深度差在一个体素对角线内。dynamic 为 z-buffer 胜出的动态点。 |
| 时间与溯源 | 各快照 `source.json`、索引 | 标出 scene_id、snapshot_id、实际用到的源帧和各资源时间。精确纳秒均为十进制字符串，JS 用 BigInt；原版导出器会把秒舍入 4 位。计算用时和墙钟完成时刻不参与采集时钟换算。 |

使用原版 `rv.geom` 刚体变换，并在 NumPy 上实现 `rv.memory.PointMemory.fuse_insert` 的逐帧体素投票及权重封顶规则，每个体素每批次一票。动态点在融合前分离。没有被标为动态的错误观测可能长期留在静态图中；此实现未运行自由空间清除。exporter 的分位数边界要求至少一个静态点，全动态首帧会收到明确错误。可用性、遮挡误差和复验命令见 [结果报告](../../reports/DIY-D/RESULT.md)。

## v2.0 双相机记录及历史回放

继续接受 v1 的已归零 rig 或旧 B 合成 profile。B 的规范 snapshot.json 恢复源世界坐标，lidar.json 中的每次采样有独立外参；这些文件需与 observations.json 同目录且身份一致。使用 `--front-camera ID` 指定前相机。未指定时按 rig 标定的光轴识别前向；多前向机位须显式选择。传 `--require-sync` 以原版 20 ms 容差检查同步，整段零组时报错；`--sync-rig` 允许错时数据按单路历史曝光回放。正常组、缺帧及错时均保留逐相机状态。时间统一使用字符串纳秒，不跨批次借用照片。

`--key-every N` 控制持久化间隔；每个采样组均参与增量融合，机位可用集合变化及末组也保存快照。每个 build 或 web 可独立使用。trajectory.json 索引每次曝光的原始字节、朝向、时间、可用性和位姿；索引记录的 raw/ 路径相对包根。逐快照 source.json 给出截至当时的来源、米制 PLY/视图约定与恢复矩阵。world_origin_m 是从输入平移中减去的米数，T_source_world_local 则显式把产物中的点送回源世界。原版 timeline.front 允许为 null。

`--conservative` 在输出投影中将深度不连续或局部采样不足的像素置回未知。rejection.png 的位 0/1 分别表示近处表面和采样稀疏。C 的 frame.json 使用整数中心 K；同目录下的动态未判定掩码须与已知动态、未知支持分别解读。缺动态标签时历史图可能含活动物体残影。

```bash
python -m cfsd.geometry build "$RIG/observations.json" "$OUT/build" --front-camera front --require-sync --key-every 100 --voxel .12 --conservative
python -m cfsd.geometry export "$OUT/build" "$OUT/web"
python -m cfsd.geometry replay "$OUT/web" --at-ns 1800000011507000123
```

回放选择不晚于请求时刻的最近已保留快照，早于首快照时退出 2。嵌入调用可初始化一次 `cfsd.geometry.replay.ReplayIndex` 后重复 lookup。共同记录、CPU 实测、同一输入 SHA 和各消费端的复跑命令见 [第二轮报告](../../reports/DIY-D/round2/RESULT.md)。
