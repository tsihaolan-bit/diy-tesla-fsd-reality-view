# 第四轮复跑

在 A 本轮成果提交的仓库根目录执行。执行环境需要 Python 3.12、Git、curl、系统 Chromium、FFmpeg 与 ffprobe。每次切换到新输出目录，重跑不覆盖失败留证。首次准备读取 GitHub、PyPI 与 A 的固定前端依赖；有私有 Git 对象库和验证过的离线包后，演示进程只访问回环地址。

## 准备三份独立输入

```bash
set -eu
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=
R4_RUN=$(mktemp -d)
R4_REPO=https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view.git
R4_B=da100b3c4061b4b0243e6bc591fb2bfeae9fbf01
R4_D=685d9c4a5a62f5afe32a7f6100243125cf38eb51
R4_E=1c03868fcab345db8121c1737a2211e72ec7505f
git init --bare "$R4_RUN/peers.git"
git --git-dir="$R4_RUN/peers.git" fetch --depth=1 --no-tags "$R4_REPO" "$R4_B" "$R4_D" "$R4_E"
mkdir "$R4_RUN/b"
git --git-dir="$R4_RUN/peers.git" archive "$R4_B" | tar -x -C "$R4_RUN/b"
python3 -m venv "$R4_RUN/venv"
R4_PY="$R4_RUN/venv/bin/python"
"$R4_PY" -m pip install -r cfsd/repro/requirements-cpu.txt -r cfsd/repro/requirements-browser.txt \
  -r "$R4_RUN/b/cfsd/sensors/requirements-bag.txt"
"$R4_PY" -B -m cfsd.repro.offline prepare --profile small --root "$R4_RUN/a-package"
curl -fLsS --max-time 45 --max-filesize 5000000 -o "$R4_RUN/redwood.zip" \
  https://github.com/isl-org/open3d_downloads/releases/download/20220301-data/SampleRedwoodRGBDImages.zip
(cd "$R4_RUN/b" && "$R4_PY" -B -m cfsd.sensors.round4_capture --resolution 64x40 --layout front --profile full \
  --output "$R4_RUN/turn" --evaluation "$R4_RUN/turn-evaluation")
(cd "$R4_RUN/b" && "$R4_PY" -B -m cfsd.sensors.capture_sequence \
  --variant full --seed 42002 --output "$R4_RUN/r2")
(cd "$R4_RUN/b" && "$R4_PY" -B -m cfsd.sensors.isaac_protocol \
  --input "$R4_RUN/r2" --output "$R4_RUN/ros-bag")
r4() {
  "$R4_PY" -B -m cfsd.repro.demo run --a-package "$R4_RUN/a-package" \
    --git-store "$R4_RUN/peers.git" --b-sha "$R4_B" --d-sha "$R4_D" --e-sha "$R4_E" "$@"
}
```

## 按样例启动

```bash
r4 --sample redwood --input "$R4_RUN/redwood.zip" --root "$R4_RUN/indoor" --algorithm live --pace source
r4 --sample synthetic --input "$R4_RUN/turn" --root "$R4_RUN/turn-live" --algorithm live --pace source --repeats 3
r4 --sample ros --input "$R4_RUN/ros-bag" --root "$R4_RUN/ros" --algorithm live --pace source --bag-seconds 5
```

每个输出根目录有 `demo.json` 和 `stages.csv`。样例目录的 `result.json` 含输入/输出 SHA、时钟及状态，`rig/`、`d/`、`replay-inventory.json` 可供无网复播。短的公开和 ROS 样例记录实际像素与末批时序，只有 30 秒主档验收首绘早于末批。

已转换的 B episode 传 `--sample episode --input EPISODE_DIR`，A 读取根部 `episode.json` 和 `observed/`。实采 Isaac 原包经授权后用 `--sample ros --authorized-isaac --bag-seconds 30`；同一授权亦用于其转换成品。普通 B 录包目录或 ZIP 用 `--sample capture`。本轮云端测试无需 Isaac 或 ROS 守护进程。

## 对照、压力、路面诊断

```bash
r4 --sample synthetic --input "$R4_RUN/turn" --root "$R4_RUN/turn-whole" --algorithm whole
r4 --sample synthetic --input "$R4_RUN/turn" --root "$R4_RUN/turn-max" --algorithm live --pace max
(cd "$R4_RUN/b" && "$R4_PY" -B -m cfsd.sensors.round4_capture --resolution 640x480 --layout front --profile short \
  --output "$R4_RUN/high-input" --evaluation "$R4_RUN/high-evaluation")
r4 --sample synthetic --input "$R4_RUN/high-input" --root "$R4_RUN/high" --algorithm live --pace max \
  --profile high --voxel .018 --point-limit 350000 --budget-seconds 10
r4 --sample synthetic --input "$R4_RUN/high-input" --root "$R4_RUN/fallback" --algorithm live --pace max \
  --sample-limit 15000 --point-limit 40000 --budget-seconds 75
(cd "$R4_RUN/b" && "$R4_PY" -B -m cfsd.sensors.round4_capture --resolution 320x240 --layout front-side --profile short \
  --output "$R4_RUN/fault-input" --evaluation "$R4_RUN/fault-evaluation")
r4 --sample synthetic --input "$R4_RUN/fault-input" --root "$R4_RUN/faults" --algorithm live --pace max \
  --fault network-faults --sample-limit 15000 --point-limit 40000 --budget-seconds 75
(cd "$R4_RUN/b" && "$R4_PY" -B -m cfsd.sensors.road_probe --output "$R4_RUN/kit-road")
```

高档限额只覆盖 D 活动阶段，从启动生产和消费子进程计。压力失败后换新根目录复跑带采样和点数上限的同一输入。道路命令仅产出单帧稀疏深度诊断。当前样本无连续位姿，无法跑整段重建。原图、公开数据派生视频和许可待确认媒体保留在本地私有目录。

## 无网复播与录屏

```bash
"$R4_PY" -B -m cfsd.repro.demo replay --root "$R4_RUN/turn-live" \
  --case synthetic-01 --out "$R4_RUN/replay-check"
"$R4_PY" -B -m cfsd.repro.demo replay --root "$R4_RUN/turn-live" \
  --case synthetic-01 --out "$R4_RUN/replay-browser" --serve
"$R4_PY" -B -m cfsd.repro.e2e_video --mode sync --matrix "$R4_RUN/indoor" \
  --case redwood-01 --out "$R4_RUN/video-indoor"
"$R4_PY" -B -m cfsd.repro.e2e_video --mode sync --matrix "$R4_RUN/ros" \
  --case ros-01 --out "$R4_RUN/video-ros"
r4 --sample synthetic --input "$R4_RUN/turn" --root "$R4_RUN/video-turn" --algorithm live \
  --pace source --record-operation --budget-seconds 100
```

自动复播命令核对 A 包、固定 E 文件、D 索引和 B/D 私有资产的 SHA 后，通过浏览器读回实际像素和相机原片。若本地缓存损坏，保留 `replay.json` 与失败文件路径，换新的运行目录重新生成。录屏另跑，计时基准独立执行。

合成实时 MP4 写入 `video-turn/synthetic-01/video/operation.mp4`。室内录像保存于自己的 `video-indoor/operation.mp4`。

## 录制墙钟负例

只在私有副本执行。使用同一个 `observed/`，移除父级录制元数据。完整录包数据保留。

```bash
mkdir "$R4_RUN/no-wall"
cp -a "$R4_RUN/ros/ros-01/episode/observed" "$R4_RUN/no-wall/observed"
jq 'del(.recording)' "$R4_RUN/ros/ros-01/episode/episode.json" > "$R4_RUN/no-wall/episode.json"
r4 --sample episode --input "$R4_RUN/no-wall" --root "$R4_RUN/no-wall-result" --algorithm whole
jq '.cases[0].input | {prefix_sha256,capture_wall_duration_ns,capture_wall_to_host_offset_ns}' "$R4_RUN/no-wall-result/demo.json"
```
