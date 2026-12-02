# DIY-P0-E-005 · 纯 DIY 与阶段事件首发

E 的浏览器事件现在带 HTTP、原片解码、renderer 生命周期、SPZ 初始化和像素读回的同页时间。首个独立入口复用第四轮固定的 KITTI 000008 单帧作为真实道路回归；连续记录以第五轮 B/D 固定包为准。

- KITTI 的 `static.spz` SHA-256 为 `12503fc9dec3ac9126a5cfbca2c4ea4b7d98245ecc76f97ebe7e18259b939dd0`，与第四轮产物一致。按第四轮报告的「KITTI 单帧」命令生成 `road-live-fixed`，保留当地数据条款和无全局位姿限制。[固定复跑输入](../round4/RESULT.md)
- 如果已有第四轮 30 秒纯 DIY 的 D 增量目录，换用 `--live-export "$V/syn-live-full" --final-cutoff-ns 1800000028907000123`。输入清单 SHA-256 `1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad`。

```bash
export R=/workspace/scratch/diy-e-r2
export V=/workspace/scratch/diy-e-r4
python3 -B -m cfsd.viewer.serve --offline --port 18850 \
  --live-export "$V/road-live-fixed" --final-cutoff-ns 0 --a-package "$R/a-demo"
# 另开终端
DIY_R4_URL=http://127.0.0.1:18850 DIY_R4_CASE=ready DIY_R4_OUT=/tmp/e005-first \
  node cfsd/viewer/tests/round4.cjs
```

同页 `window.diySyncReplay.events()` 返回 `snapshot_received`、`geometry_first_paint`、`view_drawn`、`view_switch_drawn` 和 `final_snapshot_interaction_ready`。`stages.static_init_started_ms` 至 `static_decoded_ms` 是 Spark 静态资产请求与初始化的合计；`frame_prepared_ms` 还包括动态帧准备。几何事件必须带实际像素差和同一快照身份。本机首测 KITTI 读回 5,098 个变化像素，末帧切侧视通过。

## 连续真实观测交接

B `fc6f12640153fb78994b221aff4d00dba42a335d` 的 AZIMUT-3 官方 ROS 示例取 30 秒窗口。RGB-D 原始跨度 29.986566607 秒，198 帧建图、49 帧独立留出。以下复用 B 输出的 `$V/robot/rig`，观测索引 SHA-256 `5367977d486ac351f7e0aa64d6baf882482dd498ec98e7114735fb98ba3bee58`。数据来源、传感器和媒体许可见 [B 交接](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/fc6f12640153fb78994b221aff4d00dba42a335d/reports/DIY-B/round5/HANDOFF.md)。

```bash
export V=/workspace/scratch/diy-e-r5
export R=/workspace/scratch/diy-e-r2
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=
(cd "$V/D" && python3 -B -m cfsd.geometry.session_replay "$V/robot/rig" "$V/robot-d" \
  --voxel .075 --samples 12000 --points 35000 --every 65)
PYTHONPATH="$V/D:$PWD" python3 -B -m cfsd.viewer.tests.same_camera \
  "$V/robot-d" "$V/robot/rig" "$V/robot-comparison"
python3 -B -m cfsd.viewer.serve --offline --port 18853 --a-package "$R/a-demo" \
  --live-export "$V/robot-d" --b-capture "$V/robot/rig" --final-cutoff-ns 1368730093379422240
```

`$V/D` 固定于 `f231fb4182815c5bf82f84d8bf52e11e599b11ab`。D 的 6 块几何索引 SHA-256 `6cfe961e9f71b9b421ff460e8e9f8404ef4a3bcc2829155042d8e17503657bc7`，末块 SPZ `419dbad0ae8877d22699fc308e19a7f74ce96c526d4297c8c53812e11651ff39`。浏览器路径 `/sync?live=1&dpr=.35`。同机位重投影使用真实相机 K、D 的同源位姿和 B 原片，逐帧核验 RGB 与曝光身份。输出图片留私有目录。[逐快照哈希](ROBOT_PAIRS.json)
