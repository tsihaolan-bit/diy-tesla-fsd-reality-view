# 第七轮 CPU 复跑

在 A 成果分支检出根目录运行。依赖沿用私有 CPU Python、NumPy、Pillow、Playwright、Chromium 和 FFmpeg。SwiftShader 通过 Chromium 实际 WebGL renderer 字符串核实。`R7_PY` 指向该 Python。以下命令的输出都放在自己的私有目录。源录制、派生 PNG 和 MP4 保存在该目录。 [依赖准备和 AZIMUT-3 原片转换](../round6/RUN.md)

```bash
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=
R7_PY=/path/to/private/python
r=$(mktemp -d)
repo=https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view.git
b=38f209164a8915bd48eae9975c00770b5e985218
d=97ef3c48cb1cc4dd1a5719993f14bba46d936777
e=77ef8577551aafff98ece7505a8d54e1e36a2731
d5=6713726fbb082ab544e92b2d177e1016c53b369d
d7=9a07e49876101cbbf52f2f5ef5182085baa70940
e7=06f8f31fb73c824fda8b5c2ec05ac6bbbf784895
e7queue=ca6fdeb7ffe2ec30003b12b07c47306160c28bdf
git init --bare -q "$r/peers.git"
git --git-dir="$r/peers.git" fetch --depth=1 --no-tags "$repo" "$b" "$d" "$e" "$d5" "$d7" "$e7" "$e7queue"
mkdir "$r/B" "$r/D5" "$r/D7" "$r/E6" "$r/E7" "$r/E7queue" "$r/k04" "$r/k09"
git --git-dir="$r/peers.git" archive "$b" cfsd/sensors rv | tar -x -C "$r/B"
git --git-dir="$r/peers.git" archive "$d5" cfsd/geometry tools rv | tar -x -C "$r/D5"
git --git-dir="$r/peers.git" archive "$d7" reports/DIY-D/round7/geometry-fixed | tar -x -C "$r/D7"
git --git-dir="$r/peers.git" archive "$e" cfsd/viewer viewer | tar -x -C "$r/E6"
git --git-dir="$r/peers.git" archive "$e7" cfsd/viewer viewer | tar -x -C "$r/E7"
git --git-dir="$r/peers.git" archive "$e7queue" cfsd/viewer viewer | tar -x -C "$r/E7queue"
git --git-dir="$r/peers.git" show "$d5":reports/DIY-D/round5/road/checkpoints.zip > "$r/k04.zip"
git --git-dir="$r/peers.git" show "$d":reports/DIY-D/round6/kitti-geometry.zip > "$r/k09.zip"
unzip -q "$r/k04.zip" -d "$r/k04"
unzip -q "$r/k09.zip" -d "$r/k09"
"$R7_PY" -B -m cfsd.repro.offline prepare --profile small --root "$r/vendor"
(cd "$r/B" && "$R7_PY" -B -m cfsd.sensors.kitti_clip --output "$r/kitti")
```

## AZIMUT-3 两档

`AZ` 指向上述 R6 入口转换生成的固定 29.987 秒 `observed`。每档三次，浏览器和发布输出逐次独立。每轮末批追平并确认可交互后才点击历史，避免操作影响首绘、融合和末批计时。`demo.json`、`stages.csv` 和每轮 `result.json` 记录完整阶段。

```bash
for ms in 0 2000; do
  "$R7_PY" -B -m cfsd.repro.demo run --sample capture --input "$AZ" \
    --a-package "$r/vendor" --git-store "$r/peers.git" --b-sha "$b" --d-sha "$d" --e-sha "$e" \
    --algorithm live --pace source --b-feed --defer-history --verify-history --warm-export \
    --voxel .08 --sample-limit 12000 --point-limit 40000 --budget-seconds 115 \
    --delay-ms "$ms" --repeats 3 --root "$r/live-$ms"
done
```

## KITTI 0009 同源视频与固定发布节奏

首份 51 曝光的近邻点投影命令见 [HANDOFF](HANDOFF.md)。Spark 像素对照另生成四格离线视图，每格 48,000 点。D R7 的 48k 纯几何发布和输入的 R6 最终 SPZ 字节相同。这里的相机覆写只用于锁住 CAM02 的内参和位姿，渲染仍由各固定 SHA 的 Three/Spark 运行。比较的绝对时刻来自相机曝光。

```bash
"$R7_PY" -B -m cfsd.repro.road_views --capture "$r/kitti" \
  --old-source "$r/k09/s00040/source.json" --old-spz "$r/k09/s00040/static.spz" \
  --new-seed "$r/D7/reports/DIY-D/round7/geometry-fixed" --e6 "$r/E6" --e7 "$r/E7" \
  --package "$r/vendor" --out "$r/road-matrix"
```

独立测 E 两条显示路径。使用同一六张地图的无更改测试，固定 1,034 ms 释放间隔。启动服务器后在另一终端运行 Node 命令。Node 需能载入 Playwright。

```bash
(cd "$r/E6" && PYTHONPATH="$r/D5" "$R7_PY" -B -m cfsd.viewer.tests.road_session "$r/kitti/rig" "$r/ladder-D")
(cd "$r/E7" && "$R7_PY" -B -m cfsd.viewer.serve --offline --port 18972 --a-package "$r/vendor" \
 --live-export "$r/ladder-D" --b-capture "$r/kitti/rig" --final-cutoff-ns 1317042510139874304)
```

```bash
(cd "$r/E7" && node cfsd/viewer/tests/render_ladder.cjs --url http://127.0.0.1:18972 \
 --sizes 1242x375 --out "$r/ladder-native")
```

## v7.1 侧视

用相同地图分别运行单载和 E 常驻序列，序列为首、中、末、历史首、回末。所有路径使用原版 `side` 预置，以每个快照的车体位姿为锚，固定原生画布。采集全层、仅地图和仅自车，锁定视图矩阵并检查可见静态层数量。末快照再采 12 个持续变化的角度，FFmpeg 逐帧解码验证实际视频 PTS 与画面哈希。原片是同期前置相机，侧视来自几何渲染。

```bash
"$R7_PY" -B -m cfsd.repro.road_ghost --checkpoints "$r/k04" --viewer "$r/E7" \
  --package "$r/vendor" --out "$r/ghost-04"
"$R7_PY" -B -m cfsd.repro.road_ghost --checkpoints "$r/k09" --capture "$r/kitti" --viewer "$r/E7queue" \
  --package "$r/vendor" --out "$r/ghost-0009"
```

输出 `side.json`、`png/` 和 `side-regression.mp4`。项目派生数据许可见 KITTI 原始登记和第五轮 D 交付。选择真实曝光、画布拼接和文字标注均属派生。 [数据许可](https://registry.opendata.aws/kitti/) · [第五轮道路交接与来源](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/6713726fbb082ab544e92b2d177e1016c53b369d/reports/DIY-D/round5/road/README.md)

## v7.1 修复前后与量测验收

只读取得 D 分层发布、E 的侧视版本和 C 的共同机位。静态地图保留原始截止。分层地图同时提供同一曝光的 `objects/f00000.spz`。候选含动态对象时使用 E 的 bundle 回退路径。每次切换重开当前 bundle，仍核查同一屏幕上只画一份静态地图和当帧物体。无动态层的基线沿用常驻切换。下列命令分别生成远景共同机位的完整回归短片和原生较近侧视的无损对照。

```bash
ds=e42156fbdf9e6289bc2487bb76687cdf4531e3c4
es=f0cd987f984ea52f0b6042cdc6881da372c08243
ec=db5a4eeeae01849ff69207c891539bc8dbe88d66
cs=e94f0cc5f4fe2718c94c4ae5f7a692888ca40ee7
git --git-dir="$r/peers.git" fetch --no-tags --depth=1 "$repo" "$ds" "$es" "$ec" "$cs"
mkdir "$r/D-side" "$r/E-side" "$r/E-controls" "$r/k04-fixed"
git --git-dir="$r/peers.git" archive "$ds" cfsd/geometry tools rv | tar -x -C "$r/D-side"
git --git-dir="$r/peers.git" archive "$es" cfsd/viewer viewer | tar -x -C "$r/E-side"
git --git-dir="$r/peers.git" archive "$ec" cfsd/viewer | tar -x -C "$r/E-controls"
git --git-dir="$r/peers.git" show "$cs":reports/DIY-C/round7/ghost-lock.json > "$r/c-lock.json"
git --git-dir="$r/peers.git" show "$ds":reports/DIY-D/round7/side/kitti04-web.zip > "$r/k04-fixed.zip"
unzip -q "$r/k04-fixed.zip" -d "$r/k04-fixed"
for mode in lock close; do
  side=(--lock "$r/c-lock.json")
  [[ "$mode" != close ]] || side=(--stills)
  "$R7_PY" -B -m cfsd.repro.road_ghost --checkpoints "$r/k04" --viewer "$r/E-side" \
    --package "$r/vendor" --out "$r/04-$mode-before" "${side[@]}"
  "$R7_PY" -B -m cfsd.repro.road_ghost --checkpoints "$r/k04" --viewer "$r/E-side" \
    --replacement "$r/k04-fixed" --before "$r/04-$mode-before" \
    --package "$r/vendor" --out "$r/04-$mode-after" "${side[@]}"
done
```

用 R5 原版小片段入口复建九个公开观测绑定的参考快照，再计三目标的 22 cm 近邻支持。此项使用装有 SciPy 的 Python。A 的 105 文件清单和首中末交换包均逐字节匹配固定 R5。独立测量需要完整九快照，只有首中末时可以测当前车辆与背景，历史腾空样本不足。

```bash
(cd "$r/D5" && "$R7_PY" -B -m cfsd.geometry.road_clip "$r/04-raw" "$r/04-reference")
cmp "$r/04-reference/checkpoints.zip" "$r/k04.zip"
PYTHONPATH="$r/E-controls:$PWD" python3 -B -m cfsd.repro.road_ghost_support \
  "$r/04-reference/scene/web" "$r/k04-fixed" "$r/c-lock.json" "$r/04-support.json"
```

Raw 0009 复用上轮 B 输入的 41 批 `packets/`。可用固定 B 直接产生同一数据流。D 的两个容量档独立重建，以 48k 档执行同样的浏览器验收。

```bash
(cd "$r/B" && "$R7_PY" -B -m cfsd.sensors.timed_replay --input "$r/kitti/observed" --output "$r/09-feed")
(cd "$r/D-side" && "$R7_PY" -B -m cfsd.geometry.round71_raw "$r/09-feed" "$r/kitti/observed" "$r/09-split")
"$R7_PY" -B -m cfsd.repro.road_ghost --checkpoints "$r/k09" --capture "$r/kitti" --viewer "$r/E7queue" \
  --replacement "$r/09-split/fixed/web" --before "$r/ghost-0009" \
  --package "$r/vendor" --out "$r/ghost-0009-after"
```
