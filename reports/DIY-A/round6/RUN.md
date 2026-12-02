# 第六轮 CPU 复跑

在 A 成果分支的检出根目录运行。使用私有输出目录和项目的 CPU Python 环境。Chromium 使用 SwiftShader，录屏另需 FFmpeg、ffprobe 和 DejaVu Sans。原始传感器资产、生成的地图和真实录屏留在私有目录。依赖安装和 AZIMUT-3 生成见 [首份交接](HANDOFF.md) · [CPU 依赖](../round5/RUN.md)。

```bash
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=
r6=$(mktemp -d)
b=38f209164a8915bd48eae9975c00770b5e985218
d=97ef3c48cb1cc4dd1a5719993f14bba46d936777
e=77ef8577551aafff98ece7505a8d54e1e36a2731
repo=https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view.git
git init --bare -q "$r6/peers.git"
git --git-dir="$r6/peers.git" fetch --no-tags --depth=1 "$repo" "$b" "$d" "$e"
mkdir "$r6/B"
git --git-dir="$r6/peers.git" archive "$b" cfsd/sensors rv | tar -x -C "$r6/B"
"$R6_PY" -B -m cfsd.repro.offline prepare --profile small --root "$r6/vendor"
(cd "$r6/B" && "$R6_PY" -B -m cfsd.sensors.robot_capture --output "$r6/az3")
(cd "$r6/B" && "$R6_PY" -B -m cfsd.sensors.capture_prefix --observed "$r6/az3/observed" \
  --evaluation "$r6/az3/evaluation" --output "$r6/prefix")
demo6() {
  "$R6_PY" -B -m cfsd.repro.demo run --a-package "$r6/vendor" --git-store "$r6/peers.git" \
    --b-sha "$b" --d-sha "$d" --e-sha "$e" --algorithm live --pace source --b-feed \
    --defer-history --voxel .08 --sample-limit 12000 --point-limit 40000 --budget-seconds 115 "$@"
}
```

## 先测五秒，再测整段

```bash
demo6 --sample capture --input "$r6/prefix/observed" --root "$r6/prefix-run"
demo6 --sample capture --input "$r6/az3/observed" --root "$r6/robot-0" \
  --warm-export --delay-ms 0 --repeats 3
demo6 --sample capture --input "$r6/az3/observed" --root "$r6/robot-2000" \
  --warm-export --delay-ms 2000
demo6 --sample capture --input "$r6/az3/observed" --root "$r6/robot-cold" --delay-ms 0
```

每个 `demo.json` 和 `stages.csv` 记录暂存、B 规范化、D 发布和 E 的实际画布证据。计时起点与第五轮相同，为每轮 A 输入暂存之前。B 发到达的单向耗时、D 发布、E 画布跟随和切视分别以同机单调时钟记录。D 的源截止包含实际送入同批的 RGB、深度、激光和位姿约束。这些源时标独立显示。留出目录始终只交评测。

## 独立录屏

```bash
for ms in 0 2000; do
  demo6 --sample capture --input "$r6/az3/observed" --root "$r6/robot-video-$ms" \
    --warm-export --delay-ms "$ms" --record-operation
done
"$R6_PY" -B -m cfsd.repro.latency_video --normal "$r6/robot-video-0" \
  --delayed "$r6/robot-video-2000" --out "$r6/robot-comparison"
```

实时末块自动画出后再暂停、回第一个已有快照、切历史侧视并恢复实时。逐栏显示原片 ID、几何截止及自首批发送计的墙钟。配对时校验 B/D/E 固定提交、源指纹、D Web 索引、画布与采样参数。用事件表核对实际绘制和操作时刻。

## 公共来源短窗与合成回归

```bash
(cd "$r6/B" && "$R6_PY" -B -m cfsd.sensors.kitti_clip --output "$r6/kitti")
"$R6_PY" -m pip install --no-deps --target "$r6/opencv51" opencv-python-headless==5.1.0.95
(cd "$r6/B" && PYTHONPATH="$r6/opencv51" "$R6_PY" -B -m cfsd.sensors.outdoor_stereo \
  --output "$r6/outdoor")
demo6 --sample capture --input "$r6/kitti/observed" --root "$r6/kitti-e2e" --warm-export
demo6 --sample capture --input "$r6/outdoor/observed" --root "$r6/outdoor-e2e" --warm-export
(cd "$r6/B" && "$R6_PY" -B -m cfsd.sensors.round4_capture --resolution 64x40 \
  --layout front --profile full --output "$r6/synth" --evaluation "$r6/synth-eval")
demo6 --sample synthetic --input "$r6/synth" --root "$r6/synthetic-0" --warm-export --delay-ms 0 \
  --voxel .12 --sample-limit 400000 --point-limit 150000
```

KITTI 只取固定镜像有载荷的 51 帧。outdoorA 仅取一个官方示例录包中的指定 15 秒窗，可加 `--archive` 复用已有 ZIP。使用与报告一致的 OpenCV 版本复算双目深度和视觉里程计。两个独立短窗可取各自完成的 D 索引离线回放。 [B 片段来源和许可](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/38f209164a8915bd48eae9975c00770b5e985218/reports/DIY-B/round6/HANDOFF.md)

```bash
"$R6_PY" -B -m cfsd.repro.closed_replay --matrix "$r6/kitti-e2e" --case capture-01 \
  --record --out "$r6/kitti-operation"
"$R6_PY" -B -m cfsd.repro.closed_replay --matrix "$r6/outdoor-e2e" --case capture-01 \
  --record --out "$r6/outdoor-operation"
```

## 同一入口读个人机导出

个人机完成 Isaac 录制并提供已获准使用的导出后，使用相同 A 入口。原目录由 B 只读转换到私有输出，录制样本的真实时间和测试墙钟保持独立。当前仅有协议跑通证据。

```bash
demo6 --sample ros --input /private/isaac-export --authorized-isaac \
  --bag-seconds 30 --root "$r6/isaac-e2e" --warm-export
# 已由 B 转换的包可用 --sample episode 代替 --sample ros，同时移除 --bag-seconds。
```
