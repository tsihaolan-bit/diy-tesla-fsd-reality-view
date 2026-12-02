# 第五轮 CPU 复跑

命令在 A 成果提交的仓库根目录执行。需要系统 Chromium、FFmpeg、ffprobe、DejaVu Sans 字体、Python 3.12 和 Git。所有生成文件使用新私有运行目录。目录生成后可只访问本机回环做回放与录屏。分别保留按时输入、极限吞吐、录屏和失败目录。

## 准备输入与固定提交

```bash
set -eu
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=
R5=$(mktemp -d)
R5_REPO=https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view.git
R5_IMPORT=fc6f12640153fb78994b221aff4d00dba42a335d
R5_B=dcca8e231afd43c8f2036850275a4421e59e7412
R5_D=2ad89090f37d74dcb78c8d156aba5e3011bd09dd
R5_E=be6949d7fda82ce8318fed614706c7bbbc5c51af
R5_C=06d3603b913e3945e58b4c173f49eea7cd27f676
git init --bare "$R5/peers.git"
git --git-dir="$R5/peers.git" fetch --no-tags --depth=1 "$R5_REPO" "$R5_IMPORT" "$R5_B" "$R5_D" "$R5_E" "$R5_C"
mkdir "$R5/ingest"
git --git-dir="$R5/peers.git" archive "$R5_IMPORT" cfsd/sensors rv | tar -x -C "$R5/ingest"
python3 -m venv "$R5/venv"
R5_PY="$R5/venv/bin/python"
"$R5_PY" -m pip install -r cfsd/repro/requirements-cpu.txt -r cfsd/repro/requirements-browser.txt \
  -r "$R5/ingest/cfsd/sensors/requirements-bag.txt"
"$R5_PY" -B -m cfsd.repro.offline prepare --profile small --root "$R5/vendor"
(cd "$R5/ingest" && "$R5_PY" -B -m cfsd.sensors.robot_capture --output "$R5/robot")
(cd "$R5/ingest" && "$R5_PY" -B -m cfsd.sensors.round4_capture --resolution 64x40 --layout front --profile full \
  --output "$R5/turn" --evaluation "$R5/turn-eval")
r5() {
  "$R5_PY" -B -m cfsd.repro.demo run --a-package "$R5/vendor" --git-store "$R5/peers.git" \
    --b-sha "$R5_B" --d-sha "$R5_D" --e-sha "$R5_E" "$@"
}
```

B 的机器人命令获取一个 229,880,373 字节的官方 SDK 示例并只输出 30 秒窗口。已有压缩包时追加 `--archive /private/demo_mapping_bag.zip`。建图命令只读取 `observed/`，`evaluation/` 只给评测。参照 [来源和许可](https://github.com/introlab/rtabmap_ros/releases/tag/0.23.13) · [B 的校验和](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/fc6f12640153fb78994b221aff4d00dba42a335d/reports/DIY-B/round5/HANDOFF.md)。

## 实录纯 DIY、无网回放与录屏

```bash
if ! r5 --sample capture --input "$R5/robot/observed" --b-feed --algorithm live --pace source \
  --voxel .08 --sample-limit 12000 --point-limit 40000 --budget-seconds 115 --root "$R5/robot-run"; then
  printf '%s\n' 'Live observation failed; inspect D completion before replay'
fi
test -f "$R5/robot-run/capture-01/d/web/index.json"
"$R5_PY" -B -m cfsd.repro.closed_replay --matrix "$R5/robot-run" --case capture-01 --out "$R5/replay-check"
"$R5_PY" -B -m cfsd.repro.closed_replay --matrix "$R5/robot-run" --case capture-01 \
  --record --out "$R5/robot-record"
# 手动无网播放，可在回环地址打开 /sync，Ctrl+C 关闭。
(cd "$R5/robot-run/peers/E" && "$R5_PY" -B -m cfsd.viewer.serve --offline --port 18851 \
  --d-export "$R5/robot-run/capture-01/d" --b-capture "$R5/robot-run/capture-01/rig" --a-package "$R5/robot-run/a-package")
```

实时跟随失败时，已完整发布的 D 索引可独立核验和回放。选择时间轴可回看原始图像与对应截止的几何，暂停态可切换观察视角。实录视频在自己的私有目录生成。若缓存校验失败，保留失败日志并重建到新目录。原版程序合成街道复跑见 [首份交接](HANDOFF.md)。

复跑最终实录视频时，在同一份 B/D 输出上固定使用新版 E。以下步骤需要 `jq`。

```bash
R5_E_FINAL=5a56f957273922d3e5ea8e4bce3e8a9b521df60e
git --git-dir="$R5/peers.git" fetch --no-tags --depth=1 "$R5_REPO" "$R5_E_FINAL"
mkdir -p "$R5/robot-replay/peers/E"
git --git-dir="$R5/peers.git" archive "$R5_E_FINAL" cfsd/viewer viewer | tar -x -C "$R5/robot-replay/peers/E"
ln -s "$R5/robot-run/capture-01" "$R5/robot-run/a-package" "$R5/robot-replay/"
jq --arg e "$R5_E_FINAL" '.peers.E=$e' "$R5/robot-run/demo.json" > "$R5/robot-replay/demo.json"
"$R5_PY" -B -m cfsd.repro.closed_replay --matrix "$R5/robot-replay" --case capture-01 \
  --record --out "$R5/robot-record-latest"
```

## 0 ms 与 2,000 ms 单向延时

```bash
for delay in 0 2000; do
  r5 --sample synthetic --input "$R5/turn" --algorithm live --pace source \
    --delay-ms "$delay" --budget-seconds 105 --root "$R5/timing-$delay"
done
for delay in 0 2000; do
  r5 --sample synthetic --input "$R5/turn" --algorithm live --pace source \
    --delay-ms "$delay" --record-operation --budget-seconds 105 --root "$R5/video-$delay"
done
"$R5_PY" -B -m cfsd.repro.latency_video --normal "$R5/video-0" --delayed "$R5/video-2000" \
  --out "$R5/delay-comparison"
```

B 的同一队列实现处理两档。相同 1× 源节奏与观测，注入的丢包、限速与随机抖动关闭。每个样例的 `packets/sends.jsonl` 与 `packets/receipts.jsonl` 记录 B 主机时钟。A 按几何截止和 B 批次 ID 连接实际绘制，再输出延迟分布。两次录制按首个已发送批次对齐。转向区间为源时轴 9–19 秒，16 秒后申请历史首块，原片和几何就绪时切侧视，23 秒后且操作结束时恢复。事件表保留实际操作与绘制时刻。若浏览器首个录制帧晚于首发，仅以带标识的等待画面填充这段间隙，结尾补最后一帧对齐两栏长度。

## 档位和室内备用来源

```bash
r5 --sample synthetic --input "$R5/turn" --algorithm live --pace source --repeats 3 --root "$R5/main"
r5 --sample synthetic --input "$R5/turn" --algorithm live --pace max --root "$R5/max"
for spec in 320x240 640x480; do
  (cd "$R5/ingest" && "$R5_PY" -B -m cfsd.sensors.round4_capture --resolution "$spec" --layout front \
    --profile short --output "$R5/input-$spec" --evaluation "$R5/eval-$spec")
  for pace in source max; do
    r5 --sample synthetic --input "$R5/input-$spec" --algorithm live --pace "$pace" \
      --voxel .12 --sample-limit 12000 --point-limit 40000 --root "$R5/$spec-$pace"
  done
done
"$R5_PY" -B -m cfsd.repro.lounge --out "$R5/lounge"
r5 --sample capture --input "$R5/lounge/observed" --algorithm live --pace source \
  --voxel .05 --sample-limit 12000 --point-limit 40000 --root "$R5/lounge-run"
```

Stanford Lounge 只做有真实 RGB-D 的室内备用对照。帧索引和标称 30 Hz 提供回放节奏，原始采集墙钟未记录。数据使用须署名 Qianyi Zhou 与 Vladlen Koltun，并引用 *Dense Scene Reconstruction with Points of Interest*。 [数据来源与条款](https://qianyi.info/scenedata.html)

原版全量历史跳转复核需要 `original` 离线包。复跑前保持其它浏览器关闭。

```bash
"$R5_PY" -B -m cfsd.repro.offline prepare --profile original --root "$R5/original"
"$R5_PY" -B -m cfsd.repro.offline replay --root "$R5/original" --port 0
```

将回环服务打印的地址赋值给 `R5_ORIGIN`，在另一终端复用 `R5`、`R5_PY` 并运行。

```bash
if timeout 130s "$R5_PY" -B -m cfsd.repro.offline_browser --origin "$R5_ORIGIN" --root "$R5/original" \
  --tier full --dpr .42 --viewport 768 512 --history-only --out "$R5/history-full"; then
  printf '%s\n' 'Full history check completed'
else
  printf 'Full history exit %s\n' "$?"
fi
timeout 110s "$R5_PY" -B -m cfsd.repro.offline_browser --origin "$R5_ORIGIN" --root "$R5/original" \
  --tier lite --dpr .42 --viewport 768 512 --history-only --out "$R5/history-lite"
```

## C 的隔离留出

```bash
R5_C_D=89f1d817f6f9a35c2e5d02ea3de9cfb9abe6faf1
git --git-dir="$R5/peers.git" fetch --no-tags --depth=1 "$R5_REPO" "$R5_C_D"
mkdir "$R5/quality-C" "$R5/quality-D"
git --git-dir="$R5/peers.git" archive "$R5_C" cfsd/enhance | tar -x -C "$R5/quality-C"
git --git-dir="$R5/peers.git" archive "$R5_C_D" cfsd/geometry rv | tar -x -C "$R5/quality-D"
(cd "$R5/quality-C" && PYTHONPATH="$R5/quality-D" "$R5_PY" -B -m cfsd.enhance.clip_quality \
  "$R5/robot/observed/capture.json" "$R5/robot/evaluation/reference.json" "$R5/quality" --camera-id front)
```

下面将同一完整 D 地图交给 C 的历史地图评分。复用原 B 输入，避免把未来快照或留出目标交给建图。

```bash
R5_C_FINAL=014d9a9b063cb2a74510349d4e2675f5ac27368c
git --git-dir="$R5/peers.git" fetch --no-tags --depth=1 "$R5_REPO" "$R5_C_FINAL"
mkdir -p "$R5/maps/scene" "$R5/maps/demo" "$R5/maps-C" "$R5/maps-D"
git --git-dir="$R5/peers.git" archive "$R5_C_FINAL" cfsd/enhance | tar -x -C "$R5/maps-C"
git --git-dir="$R5/peers.git" archive "$R5_D" cfsd/geometry rv tools/export_web3d.py | tar -x -C "$R5/maps-D"
ln -s "$R5/robot-run/capture-01/d/build" "$R5/maps/scene/build"
ln -s "$R5/robot-run/capture-01/d/web/index.json" "$R5/maps/demo/frames.json"
(cd "$R5/maps-C" && PYTHONPATH="$R5/maps-D" "$R5_PY" -B -m cfsd.enhance.robot_maps \
  "$R5/robot" "$R5/maps" "$R5/map-quality")
```

D/C 的独立 KITTI 道路短窗及 TUM 手持录包使用各自的固定输入与许可。 [KITTI](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/6713726fbb082ab544e92b2d177e1016c53b369d/reports/DIY-D/round5/road/README.md) · [C 的全量结果](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/014d9a9b063cb2a74510349d4e2675f5ac27368c/reports/DIY-C/round5/RESULT.md)
