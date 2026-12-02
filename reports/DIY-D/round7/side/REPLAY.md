# v7.1 复跑 · D 建图、E 读回与 G 离线训练

所有命令从 D 成果检出根目录执行。Python 3.12、NumPy、Pillow 可建图，距离复核需要 SciPy。浏览器测试使用 Node、Playwright、pngjs、Chromium 及已有私有离线 Three/Spark 依赖，`JS` 指向相应 node_modules。训练机、真实侧向相机及视频编码器均不参与下面的 CPU 建图比较。

```bash
set -e
w=$(mktemp -d)
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
python -m cfsd.geometry.road_clip "$w/raw" "$w/original"
python -m cfsd.geometry.road_clip "$w/raw" "$w/fixed" --split-lead-vehicle
cmp "$w/original/checkpoints.zip" reports/DIY-D/round5/road/checkpoints.zip
python -m cfsd.geometry.round71_evidence "$w/original/live" "$w/fixed/live" "$w/geometry-check" 04
cmp "$w/geometry-check/fixed-web.zip" reports/DIY-D/round7/side/kitti04-web.zip
```

固定 C 的测量区域、覆盖距离和世界侧视相机。固定 E 的测量射线检查和实际 WebGL 读回接口。先分别启动两个本机 Viewer 服务。

```bash
e=db5a4eeeae01849ff69207c891539bc8dbe88d66
c=e94f0cc5f4fe2718c94c4ae5f7a692888ca40ee7
git fetch --no-tags origin "$e" "$c"
mkdir "$w/E"
git archive "$e" cfsd/viewer viewer/viewer3d.html | tar -xC "$w/E"
git show "$c:reports/DIY-C/round7/ghost-lock.json" > "$w/lock.json"
export PYTHONPATH="$w/E:$PWD"
for variant in original fixed; do
  python -m cfsd.viewer.tests.side_controls "$w/original/live/web" "$w/$variant/live/web" "$w/lock.json" "$w/$variant-controls.json"
done
python -m cfsd.viewer.serve --offline --port 18873 --live-export "$w/original/live" --deps "$JS" --final-cutoff-ns 5207869000 > "$w/original-viewer.log" 2>&1 &
original_server=$!
python -m cfsd.viewer.serve --offline --port 18874 --live-export "$w/fixed/live" --deps "$JS" --final-cutoff-ns 5207869000 > "$w/fixed-viewer.log" 2>&1 &
fixed_server=$!
trap 'kill "$original_server" "$fixed_server" 2>/dev/null || true' EXIT
for port in 18873 18874; do
  for attempt in {1..40}; do curl -fsS "http://127.0.0.1:$port/live.json" > /dev/null 2>&1 && break; sleep .25; done
done
node cfsd/geometry/tests/round71_side.cjs http://127.0.0.1:18873 "$w/visible-before" "$w/lock.json"
node cfsd/geometry/tests/round71_side.cjs http://127.0.0.1:18874 "$w/visible-after" "$w/lock.json"
python -m cfsd.geometry.round71_readback "$w/visible-before" "$w/visible-after" "$w/fixed/live" "$w/comparison"
```

**Raw 0009 与两档离线训练。** 下式使用 B 的原始 41 个建图包，输入与 v7.0 相同。将审核过的前车表面按源曝光分流，对照回放时保留原片。几何时间戳绑定 B 各传感器均已就绪的时刻。静态点、当前车辆和训练包各有自己的文件。模型初始化仅使用分层后的静态点。17 个有审核框的建图曝光再加一层保守的训练损失遮罩，覆盖区域内沿用训练器的 movable 标签。其他像素沿用原版 SegFormer 分类。真实训练资源、渲染速度和原版 3DGS 效果由 G 的 4090 计量。

```bash
base="$w/r7"
bash cfsd/geometry/round7_prepare.sh "$base"
python -m cfsd.geometry.round71_raw "$base/cutoff-r6/feed" "$base/kitti/observed" "$w/vehicle-raw09"
for tier in fixed high; do
  snap="$w/vehicle-raw09/$tier/build/s00040"
  python -m cfsd.geometry.round7_rig "$base/kitti/observed" "$snap" "$w/clean-offline-$tier" --current-vehicle
done
python -m cfsd.geometry.round71_evidence "$base/cutoff-r6/live" "$w/vehicle-raw09/fixed" "$w/raw09-fixed-check" 09 --observed "$base/kitti/observed"
python -m cfsd.geometry.round71_evidence "$base/high" "$w/vehicle-raw09/high" "$w/raw09-high-check" 09 --observed "$base/kitti/observed"
```

G 只取 clean-offline-fixed、clean-offline-high、D 代码及既有本地 SegFormer 模型缓存。步骤、初始化上限、相机缩放、时限与 v7.0 相同。在 G 的指定 4090 上运行以下命令，使用两个新输出目录。用训练后与该档未训练 NPZ 做同相机对照，继续使用上层 [四组视图命令](../HANDOFF.md)。若需按真实截图复核，需记录源片段／曝光、静态和当前物体 SPZ 哈希、相机矩阵与画布、Viewer 模式和视频帧 PTS。

```bash
set -e -o pipefail
for tier in fixed high; do
  timeout --kill-after=30s 30m python -Bm cfsd.geometry.round7_train "$w/clean-offline-$tier" "$w/clean-4090-$tier" 2>&1 | tee "$w/clean-4090-$tier.log"
done
```
