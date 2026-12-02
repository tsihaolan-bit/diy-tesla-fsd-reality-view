# DIY-P0-A-007 v7.1 · 侧视重影复现首份交接

KITTI 04 首、中、末从 D 固定提交 `6713726fbb082ab544e92b2d177e1016c53b369d` 的同一交换包解开，归档 SHA-256 `bd3ef2cd58d859b4f0bdb11fef999945b8cc4f02bcdabd5c309ffbb5f87fab88`。使用 E `06f8f31fb73c824fda8b5c2ec05ac6bbbf784895`、Chromium SwiftShader、1226×370，按 Viewer 原版侧视车体相对 eye `[-3,4.5,10]` / target `[3,0.5,0]`。每张图的最终投影、相机与车体矩阵独立落盘。

| 快照 | 源曝光 | 截止 ns | SPZ SHA-256 |
|---|---|---:|---|
| s00000 | `kitti04-000000` | 0 | `69aeddb8a6e673d1b72e02d0cf8b0bab0fb2099af39469f055a26f634bf51405` |
| s00020 | `kitti04-000025` | 2604383000 | `7634d3f187259fdbd5afd118a40c4b92dd1eafa765aecebdef9b5d3ac92361b1` |
| s00040 | `kitti04-000050` | 5207869000 | `578b2ad001316aee04e72b3a7c48a673b44348cfc285da2924c6cf3c18e36a60` |

该末快照单独开页只载入一份静态 SPZ，关闭自车图层后仍出现多处相似白色车尾。同期前置原片的当前白色厢车与围墙和标线可清楚辨识。常驻顺序切换、历史回看、返回实时均只挂一份可见静态 mesh 与一个 Spark renderer。旧常驻路径中、末的首次切换像素与单载有差异，重返末图时合成 PNG 哈希逐字节一致。实拍短窗与 G 原截图的关系未确认。首份 MP4 有 96 帧明确标注的定格与 12 帧侧视移动，移动段解码画面哈希各异。 [真实回执、相机、SPZ 与逐帧 PTS](evidence/kitti04-first-side.json)

```bash
# 先按 RUN.md 准备 $r 与 $R7_PY
"$R7_PY" -B -m cfsd.repro.road_ghost --checkpoints "$r/k04" --viewer "$r/E7" \
  --package "$r/vendor" --out "$r/ghost-04"
```

实际首测产物在 `/workspace/scratch/diy-a-round7/ghost-04-base`，包括 `side-regression.mp4`、`png/single-2-geometry.png` 和 `s00040/current.png`。记录的相机矩阵可供 C/D/E 对齐。R5 固定输入只读，媒体留在私有环境。 [复跑完整输入](RUN.md) · [R5 D 来源及许可](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/6713726fbb082ab544e92b2d177e1016c53b369d/reports/DIY-D/round5/road/README.md)
