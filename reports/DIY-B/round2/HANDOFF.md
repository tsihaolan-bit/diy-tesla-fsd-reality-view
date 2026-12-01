# DIY-P0-B-002 公共录制交接

录制名 `diy-b-turn-occlusion`，录制格式 v2.0，确定性种子 42002。模拟平台在有仓储道具的静态场景内转弯，移动挡板横穿，左机位有局部显露，前机位在采样槽 125–131 缺帧。合成像素和运动轨迹均由程序生成。RGB 为 64×40 PPM，深度为注册的毫米光轴 Z（NPY），小段 LiDAR 使用第一命中表面稀疏采样，ID 为 `synthetic_lidar_front`。未保留的表面不出现在采集输入中。

| 变体 | 时长与保留帧 | 左相机偏移 | SHA-256（`SHA256SUMS` 文件） |
|---|---|---|---|
| full | 30 s，front 293 / left 300 | 7 ms | `1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad` |
| short | 3 s，front 23 / left 30 | 7 ms | `f1296f5d5c302b0a68b8bc3d146de9f52828d12a476970de5a1ac919a3019da9` |
| skew33 | 3 s，front 23 / left 30 | 33 ms | `736932b09ed3f5fa60e1f3a061571a57e4ed74011145edd51a437e29a588e3ad` |

每机位名义频率为 10 Hz。`short` 取完整记录的槽 115–144，同 ID 的 RGB、深度、LiDAR 和曝光在两个变体中相同。`skew33` 用同一场景和轨迹按 33 ms 错时重新采样左机位。源世界为米制 FLU，首个录制参考时钟为 `1799999999000000123` ns。所有精确纳秒使用十进制字符串。使用源帧 ID `left-0118` 的同一已观测像素做坐标测试，`known_point.json` 单独给出记录中的深度与源世界点。

在 B 成果检出根目录运行，使用 Python 3.12、NumPy 2.3.5 和 Pillow 13.0.0。

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=
work=$(mktemp -d)
variant=short
python -m cfsd.sensors.capture_sequence --variant "$variant" --seed 42002 --output "$work/$variant"
(cd "$work/$variant" && sha256sum -c SHA256SUMS --status && sha256sum SHA256SUMS)
python -m cfsd.sensors build --manifest "$work/$variant/capture.json" \
  --calibration "$work/$variant/calibration.json" --output "$work/$variant-rig"
python -m cfsd.sensors validate-capture --data "$work/$variant-rig" --load-rig
PYTHONPATH="$DIY_D_CHECKOUT:$PWD" python -m cfsd.geometry build "$work/$variant-rig/observations.json" "$work/d-build"
```

需要评估统计时，在生成命令中另加 `--truth "$work/$variant-eval-only"`，该目录须在录制目录之外，不传给 D。D 从 Rig 目录读取 `observations.json` 及相对资源。E 可按 `rig.json` 中的 `front`、`left` 选图，用 `snapshot.json` 的 `camera_id + rig_index` 找原始曝光。原版 loader 的默认容差下，本次 `short` 已实测返回 23 个 master 组。后续提交将补齐严格同步准入、诊断与 bag 入口。

## 严格准入与回放

第二轮正式使用 `build-recording`，参数与上面的 `build` 一致。它默认拒收没有同步组的 `skew33`，退出码为 2。用 `--mode diagnostic` 可保留两路可读记录及错时统计。使用 `validate-recording --data "$work/$variant-rig"` 复验同步索引、实际 native loader 计数及原世界往返。

E 的真实交接经过离线目录入口验证。整段在首个截止点提供 front/left，在槽 125 只提供 left-0125，在槽 132 恢复 front/left。可直接用 [切换与来源标签用例](cross_check.json) 核对。[入口说明](../../../cfsd/sensors/ROUND2.md)

[下载 3 秒原始录制 ZIP](short-recording.zip)。解包后从 `short/` 执行 `sha256sum -c SHA256SUMS --status`。ZIP 的 SHA-256 为 `eb30874e86ee0b655fdddad48ab7f1894b360fa8665eed3a3b4fa36ac927e42d`。
