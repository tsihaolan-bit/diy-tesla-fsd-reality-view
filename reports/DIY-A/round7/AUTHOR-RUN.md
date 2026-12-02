# v7.3 作者原版 Pittsburgh 复跑

任务提交 `843522775f233a471a2b735c5ac122133e337c56`。先做作者成品浏览器实录，再用同一原始观测重建。作者指南将浏览器已训练地图和实时 GPU fixer 分别交付。以下只配置路径、单个片段和录制，作者算法和 Viewer 按固定源码运行。 [作者指南](https://github.com/faceninjahq/diy-tesla-fsd-reality-view/blob/f85a15bfb09632c1699358f60fde584cc8795bbe/REPRODUCE.md)

```bash
W=$(mktemp -d)
AUTHOR_SHA=f85a15bfb09632c1699358f60fde584cc8795bbe
LOG_ID=04994d08-156c-3018-9717-ba0e29be8153
R7_PY=/path/to/python-with-playwright
mkdir "$W/upstream"
git -C "$W/upstream" init -q
git -C "$W/upstream" remote add origin https://github.com/faceninjahq/diy-tesla-fsd-reality-view.git
git -C "$W/upstream" fetch --depth=1 origin "$AUTHOR_SHA"
git -C "$W/upstream" checkout --detach FETCH_HEAD
test -z "$(git -C "$W/upstream" status --porcelain)"
```

## Way A · 作者成品实际操作

从作者发布取得 `diy-tesla-fsd-reality-view-site.zip` 和 `SHA256SUMS.txt`。在私有工作区验指定包后解开，作者的静态分发入口为 `site/index.html`。源归档与录屏分处两个目录。访问公开版时直接用 [FaceNinja Lab](https://faceninja.net/lab/diy-tesla-fsd-reality-view/) 的 Pittsburgh Viewer 网址，记录实际影片来源与响应内容的哈希。 [作者发布](https://huggingface.co/faceninjahq/diy-tesla-fsd-reality-view)

```bash
A_RELEASE=/private/author-release
SITE_ZIP=diy-tesla-fsd-reality-view-site.zip
(cd "$A_RELEASE" && grep -F " $SITE_ZIP" SHA256SUMS.txt | sha256sum -c -) || exit 1
unzip -q "$A_RELEASE/$SITE_ZIP" -d "$W"
(cd "$W/site" && python3 -m http.server 18979 --bind 127.0.0.1)
```

在 A 交付分支根目录另起终端录制。先观察首绘，再录制跟随、播放、暂停、定位 8.0 秒、切俯视、回跟随、开关原片。恢复动作由作者页面控件执行。录屏在独立目录输出 H.264 MP4、逐阶段回执和实际抓取帧。默认使用作者页面的档位规则，`--lite` 选择作者随包提供的低档，记录所用点数和 WebGL renderer。匹配重建录像时保持档位、DPR、操作与时刻一致。

```bash
"$R7_PY" -B -m cfsd.repro.pittsburgh_capture \
  --entry 'http://127.0.0.1:18979/viewer3d.html?d=scenes/pittsburgh' \
  --out "$W/view-author"
# 公开 Lab 的同一入口，或用 Lab 实际 Pittsburgh iframe 地址替换 --entry。
"$R7_PY" -B -m cfsd.repro.pittsburgh_capture \
  --entry https://faceninja.net/lab/diy-tesla-fsd-reality-view/ --out "$W/view-lab"
```

## Way B · 单个 Pittsburgh 片段原样重建

以下为 G 的独立 CUDA 环境入口。作者在 RTX PRO 6000 的 CUDA 12.8 PyTorch 2.8 容器上运行，Way B 参考空间 80 GB。按作者的 `scripts/pod_setup.sh` 在隔离容器准备 Depth Pro 2、gsplat、nvdiffrast 等依赖。Ada 单卡按指南选择 `TORCH_CUDA_ARCH_LIST=8.9`。阶段 1 下载命令沿用 `scripts/get_data.sh` 的筛选规则，只取 Pittsburgh 的相机、标定和自车位姿。权重包及相关许可从作者发布获取，基础模型的缓存 `HF_HOME` 指向私有目录。

```bash
G_PY=/path/to/official-cuda-python
A_RELEASE=/private/author-release
export RV_HOME="$W/runtime" HF_HOME="$W/hf" TORCH_CUDA_ARCH_LIST=8.9 CUDA_VISIBLE_DEVICES=0
OBS="$RV_HOME/data/av2/$LOG_ID"
aws s3 cp --no-sign-request --recursive \
  "s3://argoverse/datasets/av2/sensor/val/$LOG_ID/" "$OBS/" --exclude '*' \
  --include 'sensors/cameras/ring_*' --include 'calibration/*' --include 'city_SE3_egovehicle.feather'
WEIGHT_ZIP=diy-tesla-fsd-reality-view-weights.zip
(cd "$A_RELEASE" && grep -F " $WEIGHT_ZIP" SHA256SUMS.txt | sha256sum -c -) || exit 1
unzip -q "$A_RELEASE/$WEIGHT_ZIP" -d "$W/release"
WEIGHTS="$W/release/weights"
```

运行作者命令，保留每阶段原始日志与退出码。`--steps 30000 --rounds 2` 和训练使用的 Difix 权重继承作者指南。`$W/author-assets` 指向校验过的作者 code ZIP 内 `assets/`。编译和私有缓存写入自己的路径。

```bash
cd "$W/upstream"
"$G_PY" -B run.py av2 --log "$OBS" --model L --depth-w 1024 --max-depth 35 \
  --fuse-device cuda --static gs --memory fuse --segment 1 --live objects --voxel 0.08 --views none \
  --bundle "$W/bundles/av2-04994d08" --out "$W/depth-output"
"$G_PY" -B tools/train_gs.py --kind av2 --src "$OBS" --bundle "$W/bundles/av2-04994d08" \
  --out "$W/gs/av2-04994d08" --steps 30000 --rounds 2 --difix-weights "$WEIGHTS/difix_ft.pt"
"$G_PY" -B tools/track_objects.py "$W/gs/av2-04994d08"
"$G_PY" -B tools/verify_tracks.py "$W/gs/av2-04994d08" --kind av2 --src "$OBS" --labels \
  "$W/release/labels/labels_a.json" "$W/release/labels/labels_b.json" "$W/release/labels/labels_z_check.json"
"$G_PY" -B tools/clean_rest.py "$W/gs/av2-04994d08"
```

浏览器训练地图用作者 exporter 和 site builder。此入口用于和作者成品的同镜头录像。按 Way A 使用 A 录制工具和同一 8.0 秒脚本，`--entry` 指向训练后新站点 `viewer3d.html?d=scenes/pittsburgh`。

```bash
mkdir -p "$W/web-source/web3d" "$W/lite"
ln -s "$W/author-assets" "$W/web-source/assets"
"$G_PY" -B tools/export_web3d.py "$W/gs/av2-04994d08" "$W/web-source/web3d/av2-04994d08-gs"
"$G_PY" -B tools/export_web3d.py "$W/gs/av2-04994d08" "$W/lite-export" \
  --max-static 1000000 --no-front --obj-max 20000
cp "$W/lite-export/static.spz" "$W/lite/av2-04994d08-gs.static_lite.spz"
"$G_PY" -B tools/build_site.py --src "$W/web-source" --lite "$W/lite" --out "$W/rebuilt-site"
(cd "$W/rebuilt-site" && python3 -m http.server 18979 --bind 127.0.0.1)
```

GPU fixer 用作者 live server 加载同一训练图，单列 Difix 与 `nf.pt`。使用私有 GPU 环境的受控端口访问原版服务，记录 CUDA、首帧、实际帧率与原始日志。整理浏览器地图和 fixer 的两份不同测量，不把作者参考视频算作实跑产物。 [作者的 Way B 及静态导出说明](https://github.com/faceninjahq/diy-tesla-fsd-reality-view/blob/f85a15bfb09632c1699358f60fde584cc8795bbe/REPRODUCE.md#5-live-gpu-view-with-the-released-weights-way-b)

```bash
"$G_PY" -B rt/server.py --bundles "$W/gs" --port 18800 \
  --difix-weights "$WEIGHTS/difix_ft.pt" --nf "$WEIGHTS/nf.pt" \
  --car-mesh "$WEIGHTS/car_mesh.npz" --traffic-mesh "$WEIGHTS/traffic_mesh.npz"
```
