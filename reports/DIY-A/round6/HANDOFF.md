# DIY-P0-A-006 · 5 秒实录回放交接

A 在私有 CPU 上独立使用 AZIMUT-3 的 5 秒前缀跑通 B→D→E。B 的映射与留出分开，D 接收并应用 33 批，E 画出首块、最终几何并切到可交互侧视。自输入暂存开始，首绘 17.475 秒、完整几何发布 17.673 秒、末批后追平 6.917 秒。有效末块侧视像素 16,703。前缀源数据和几何不随 Git 分发。 [实际回执](evidence/prefix-pilot/demo.json) · [计时](evidence/prefix-pilot/stages.csv) · [输入与留出封签](evidence/prefix-input.json)

基线 A `7a0fb763211df4ecdb57269798989a75377a6771`，B `38f209164a8915bd48eae9975c00770b5e985218`，D `97ef3c48cb1cc4dd1a5719993f14bba46d936777`，E `77ef8577551aafff98ece7505a8d54e1e36a2731`。暂存观测索引 SHA-256 为 `9364f1ef11d95c13412fc18c2bf362441a63230b5154d4755423d1faf9666061`，D Web 索引为 `d42ee3c0b632be041d79d985b7aa6a96d218bd11043017fefd399dabaf6f4547`。

在 A 检出根目录、私有 CPU 环境执行。设置 `R6_PY` 为装有项目依赖的解释器，系统需 Chromium。若已有 B 生成的 AZIMUT-3 观测与留出，将 `robot_capture` 步骤改成指向该目录。已持有官方 SDK ZIP 时可传 `--archive /private/demo_mapping_bag.zip`。 [上轮 CPU 依赖](../round5/RUN.md) · [B 当前交接](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/38f209164a8915bd48eae9975c00770b5e985218/reports/DIY-B/round6/HANDOFF.md)

```bash
export CUDA_VISIBLE_DEVICES= OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
r6=$(mktemp -d)
b=38f209164a8915bd48eae9975c00770b5e985218
d=97ef3c48cb1cc4dd1a5719993f14bba46d936777
e=77ef8577551aafff98ece7505a8d54e1e36a2731
git init --bare -q "$r6/peers.git"
git --git-dir="$r6/peers.git" fetch --no-tags --depth=1 \
  https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view.git "$b" "$d" "$e"
mkdir "$r6/B"
git --git-dir="$r6/peers.git" archive "$b" cfsd/sensors rv | tar -x -C "$r6/B"
"$R6_PY" -B -m cfsd.repro.offline prepare --profile small --root "$r6/vendor"
(cd "$r6/B" && "$R6_PY" -B -m cfsd.sensors.robot_capture --output "$r6/az3")
(cd "$r6/B" && "$R6_PY" -B -m cfsd.sensors.capture_prefix --observed "$r6/az3/observed" \
  --evaluation "$r6/az3/evaluation" --output "$r6/prefix")
"$R6_PY" -B -m cfsd.repro.demo run --sample capture --algorithm live --pace source \
  --input "$r6/prefix/observed" --root "$r6/run" --b-feed \
  --a-package "$r6/vendor" --git-store "$r6/peers.git" --b-sha "$b" --d-sha "$d" --e-sha "$e" \
  --voxel .08 --sample-limit 12000 --point-limit 40000 --budget-seconds 115
```
