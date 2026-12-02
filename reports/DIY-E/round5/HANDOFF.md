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
