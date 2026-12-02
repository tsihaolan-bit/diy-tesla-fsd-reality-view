# DIY-P0-E-006 · KITTI Raw 0009 首份交接

B 的固定交付为 `d0ad529fd6d8197dbc41f46d19a01d067ea2a016`。已在私有 CPU 导入其 51 个 CAM02、Velodyne、OXTS 同号观测，复核建图、Rig、留出三份索引。传感器共有窗 5.155388179 秒。E 用 D 的固定引擎 `6713726fbb082ab544e92b2d177e1016c53b369d` 建出六个截止。Viewer 读取 41 张建图原片，末块为 `kitti-raw-0009-mirror-51@1317042510139874304`。10 张留出只供评测。[B 输入交接](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/d0ad529fd6d8197dbc41f46d19a01d067ea2a016/reports/DIY-B/round6/HANDOFF.md)

## 私有 CPU 复跑

将 B 提交的 `cfsd/sensors`、`rv` 解档到 `$V/B`，将 D 提交的 `cfsd/geometry`、`rv`、`tools/export_web3d.py` 解档到 `$V/D`。从 E 根目录运行，沿用已核验的 A 离线依赖目录 `$A_PACKAGE`。[A 依赖和准备命令](../round5/HANDOFF.md)

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=
(cd "$V/B" && python3 -B -m cfsd.sensors.kitti_clip --output "$V/kitti-0009")
(cd "$V/B" && python3 -B -m cfsd.sensors validate-recording --data "$V/kitti-0009/rig")
PYTHONPATH="$V/D:$PWD" python3 -B -m cfsd.viewer.tests.road_session "$V/kitti-0009/rig" "$V/d-0009"
python3 -B -m cfsd.viewer.serve --offline --port 18858 --a-package "$A_PACKAGE" \
  --live-export "$V/d-0009" --b-capture "$V/kitti-0009/rig" --final-cutoff-ns 1317042510139874304
# 另开终端
curl -fsS http://127.0.0.1:18858/live.json
```

Viewer 入口为 `http://127.0.0.1:18858/sync?live=1&quiet=1&anchor=vehicle&dpr=.25`。建图索引 SHA-256 `d6c0684354e2ee4b7bb3bb1a64e1a870dec5383997e394a2f90d52758d49cfba`，Rig 索引 `e6dab7161a9dd2e5c09cecaa49f773c39eacfd20a7c0f397fec2e2002c7a0fa0`，留出索引 `f5bae12c617ef7e9d64142a470ebad7d54cfba3fc9a8998f60bd7d78dd5cbdea`，E 复跑的 D Web 索引 `49ccc78fc3e6b9ff4b649f0590ef4cb53af67b6d2deb855cfc089c1344cf9fc6`，末块 SPZ `5dfd9fa29fa37d06864e92931e39e4c1882bcf1d376bae9b063bad237b7c2f1c`。

直接用该 D 版本的 `session_replay` 返回 `ValueError: observation precedes session origin`。首个激光扫描比相机时钟原点早 10.615950 ms。交接命令只在临时数据包里把会话原点移到首批最早测量，保留原传感器时刻、位姿及素材。原始和派生媒体在私有目录生成。KITTI 数据使用 CC BY-NC-SA 3.0 及官方条件。[KITTI 官方数据与条款](https://www.cvlibs.net/datasets/kitti/)
