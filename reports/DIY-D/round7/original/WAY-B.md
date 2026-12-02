# Pittsburgh 原版复跑交接

作者提交为 `f85a15bfb09632c1699358f60fde584cc8795bbe`。Way A 的成品和 Way B 的输入均对应 Argoverse 2 Sensor val 的 Pittsburgh Strip District，log ID 为 `04994d08-156c-3018-9717-ba0e29be8153`。原始输入来自 Argo AI 的七路环视相机、相机标定和逐时刻车体位姿，按 CC BY-NC-SA 4.0 使用。相机影像与权重请从各自发布方获取。[作者复现说明](https://github.com/faceninjahq/diy-tesla-fsd-reality-view/blob/f85a15bfb09632c1699358f60fde584cc8795bbe/REPRODUCE.md) · [许可](https://github.com/faceninjahq/diy-tesla-fsd-reality-view/blob/f85a15bfb09632c1699358f60fde584cc8795bbe/LICENSES.md)

## 先录成品

作者 Lab 的 “Open the 3D viewer” 直达下方场景。也可从已核验的作者静态包在本机启动。只取本次使用的包对应的官方 SHA256SUMS 条目，任一文件校验不通过即停止。下载主机、官方清单及文件哈希和录屏一并留存。[作者 Lab](https://faceninja.net/lab/diy-tesla-fsd-reality-view/) · [官方 Pittsburgh Viewer](https://lab-3d.faceninja.net/diy-tesla-fsd-reality-view/v1/viewer3d.html?d=scenes/pittsburgh)

在含正式包和官方清单的私有目录中执行下列命令。

```bash
set -eo pipefail
grep -E ' [ *]diy-tesla-fsd-reality-view-site\.zip$' SHA256SUMS.txt | sha256sum -c -
unzip diy-tesla-fsd-reality-view-site.zip -d playback
python -m http.server 8798 --bind 127.0.0.1 --directory playback/site
```

在独立录屏环境准备 Python Playwright 1.62.0、Chromium、Playwright 的视频编码器及 PATH 中带 libx264 的 ffmpeg。录制器只读取页面状态并操作原版控件。以下从本报告目录运行，每次使用新的输出目录。公网成品入口与本地 `viewer3d.html` 二选一。录制机实际生成 MP4 后检查可播放、车辆/静态地图已出现、镜头和时间点正确，再交付。

```bash
python -m playwright install chromium ffmpeg
python record.py http://127.0.0.1:8798/viewer3d.html scenes/pittsburgh take-A
# 可直连作者发布站的录制机
python record.py https://lab-3d.faceninja.net/diy-tesla-fsd-reality-view/v1/viewer3d.html scenes/pittsburgh take-A-online
```

两遍均固定全量地图、1280×720、DPR 1、跟车预设和初始 t=0。播放至少 3 秒，暂停，时间轴跳到 8.0 秒，分别录取跟车和俯视，最后回到跟车。对照以暂停的两个 8 秒镜头为准。原作的 `__fsd.ready`、静态 splat 数、车模与交通模板均到位才开始录制。输出含 `pittsburgh.mp4`、三张 PNG、实际地图和时间线 SHA-256、场景 URL 及实际操作时的 Viewer 状态。浏览器录到的是训练地图；GPU fixer 需另留实时证据。

## 从原始观测重建

下列命令供有 GPU 的工位在独立 Linux 环境使用，其私有卷挂在 `/workspace`。从一份空的输出卷开始。D 只在 CPU 上做了脚本语法和入口检查。作者实测机为 96 GB RTX PRO 6000；显存、CUDA 扩展和实际耗时需在执行机器上测定。原版的 pod_setup.sh 会安装系统依赖，stage2_display.sh 与 pod_setup.sh 都会在内部设置 CUDA 架构 12.0，先核实与目标 GPU 和镜像相容。

```bash
set -euo pipefail
git clone https://github.com/faceninjahq/diy-tesla-fsd-reality-view /workspace/realityview
cd /workspace/realityview
git checkout --detach f85a15bfb09632c1699358f60fde584cc8795bbe
test -z "$(git status --porcelain)"
bash scripts/pod_setup.sh
export RV_HOME=/workspace/rvhome HF_HOME=/workspace/hf
PY=/workspace/difix-venv/bin/python
log=04994d08-156c-3018-9717-ba0e29be8153
src="$RV_HOME/data/av2/$log"
scene=av2-04994d08
trained=/workspace/gs/$scene
live=/workspace/bundles_live/$scene
# /workspace/release-files 内放作者的权重压缩包及官方清单
(cd /workspace/release-files && grep -E ' [ *]diy-tesla-fsd-reality-view-weights\.zip$' SHA256SUMS.txt | sha256sum -c -)
unzip /workspace/release-files/diy-tesla-fsd-reality-view-weights.zip -d /workspace/release
mkdir -p /workspace/difix_ft
cp /workspace/release/weights/difix_ft.pt /workspace/difix_ft/
cp /workspace/release/weights/{nf.pt,car_mesh.npz,traffic_mesh.npz} /workspace/
bash scripts/get_data.sh "$RV_HOME/data" display
# display 原样取两段展示数据。以下训练、跟踪、导出和录像仅取 Pittsburgh。
bash scripts/stage2_display.sh | tee /workspace/stage2.log
test -s /workspace/bundles2/$scene/static.npz
test -s /workspace/bundles2/$scene/timeline.json
test ! -e /workspace/bundles
mv /workspace/bundles2 /workspace/bundles
"$PY" tools/train_gs.py --kind av2 --src "$src" --bundle /workspace/bundles/$scene \
  --out "$trained" --steps 30000 --rounds 2 --difix-weights /workspace/difix_ft/difix_ft.pt \
  2>&1 | tee /workspace/gs_04994d08.log
mkdir -p /workspace/bundles_live
ln -s "$trained" "$live"
"$PY" tools/track_objects.py "$live"
labels=/workspace/release/labels
for f in "$labels"/{labels_a,labels_b,labels_z_check}.json; do test -s "$f"; done
"$PY" tools/verify_tracks.py "$live" --kind av2 --src "$src" \
  --labels "$labels"/{labels_a,labels_b,labels_z_check}.json
python tools/clean_rest.py "$trained"
```

浏览器对照只需导出同一段。以下使用作者导出器和检出内逐字复制的 Viewer，在独立目录提供静态文件。执行第二条录制命令时，把下方 `D_REPORT` 指向本报告所在目录。

```bash
web=/workspace/rebuilt-pittsburgh
mkdir -p "$web/scenes"
cp -r assets viewer/viewer3d.html "$web/"
python tools/export_web3d.py "$live" "$web/scenes/pittsburgh" 2>&1 | tee /workspace/export_04994d08.log
python -m http.server 8797 --bind 127.0.0.1 --directory "$web"
# 另一终端
python "$D_REPORT/record.py" http://127.0.0.1:8797/viewer3d.html scenes/pittsburgh take-B
```

实时服务在同一独立 GPU 环境执行，成品浏览器镜头之外单独存证。

```bash
cd /workspace/realityview
bash scripts/pod_live.sh --difix-weights /workspace/difix_ft/difix_ft.pt --bundles /workspace/bundles_live
```

| 环节 | 上游启用条件及运行时证据 | D 云端实绩 |
|---|---|---|
| 深度、分割、融合 | stage2_display.sh 取 Depth Pro 2-L，宽 1024，最远 35 m，CUDA 融合，体素 0.08 m；`--segment 1 --live objects` 请求 YOLO11x-seg。记录七路深度/掩码缓存、timeline 帧数、实际对象文件和 front 照片数。移动掩码从静态记忆剔除，对象按帧单存。该脚本内部使用 grep/tail 过滤日志且未设置 pipefail，需核实文件。 | 参数和源码已核对，未建图 |
| 地图训练 | train_gs.py 单独加载 SegFormer B3；30,000 步，两轮原版 Difix 伪视图，检查两轮日志和 train_gs.json 的 steps、rounds、PSNR、splats。保留 static.npz，源 bundle 保持挂载供对象、相片和时间线符号链接读取。 | CLI 帮助通过，零训练步 |
| 跟踪与核验 | track_objects 产出 tracks.json 与 objects_rest；verify_tracks 使用原图及三份 Pittsburgh 标签，保留 tracks_raw.json。记录实际读取的标签数、保留和剔除的车辆数；缺失标签可被 glob 静默跳过。 | 两个 CLI 帮助通过，未核验车辆 |
| 清理与导出 | clean_rest 清理动态残留，保留 objects_rest_raw；训练地图导出时再按自车扫掠区域裁剪，有轨迹时也按运动交通扫掠区域裁剪。保留清理计数、导出日志、timeline/static.spz 哈希。 | 两个 CLI 帮助通过，未导出地图 |
| 实时服务 | rt/server.py 默认启用 Difix 768×432；nf.pt 存在可加载，客户端初始 nf=False。保存 Pittsburgh 场景、实际权重哈希、worker warm-up、ready 和客户端 fix_ms 等状态；仅看到 ready 不能确认交互段内 fixer 生效。 | CLI 帮助通过，未启动服务 |

完整链路的资产哈希须在实际执行机采集，包括七路照片、标定、位姿、官方权重、标签、静态 SPZ 和两个 take 的录像。D 的已测命令、返回码和阶段错误见 [CPU 记录](cpu-check.txt)。
