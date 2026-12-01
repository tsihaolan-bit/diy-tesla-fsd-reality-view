# DIY-P0-A-004 首份 CPU 交接

Open3D 公开合成室内短片已通过 B 规范化、D 首块与完整几何导出、E 离线目录读取。四对 RGB-D 均为 640×480，演示按 10 Hz 排序，未提供原始曝光时钟和采集墙钟。D 以 0.025 m 体素发布 13,071 个首块静态点、16,609 个最终静态点。MAINLINE 的参考数为 16,608，当前差 1 点。该次是接口与数据来源检查，浏览器像素和整段计时另有验收。

| 对象 | SHA-256 |
| --- | --- |
| 官方 ZIP | `4f161ba04d81cbe628fc69dac20552749f1b255b0090fe51c766e5d02355937b` |
| A 输入 `SHA256SUMS` | `7ae2395723736667c30dc126ab570f4429e2a0539b8b33e9780cf2e7b6c7d68d` |
| B `observations.json` | `a50d8e383aa3654390e73ecff5f93aaf6d45d8510228eeb1a86f902661f19f37` |
| D `web/index.json` | `59b53507da3b5634a8d4ad61903c7dc3a0669409e98b844d3db76c1add92767a` |

从首发提交 `a76186ec7860c16de841eff51c913baefe1cc967` 根目录运行，要求本机 Chromium 和 FFmpeg 用于后续浏览器验证，以下交接只需 Python、Git 和 curl。

```bash
set -eu
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
R4_RUN=$(mktemp -d)
python3 -m venv "$R4_RUN/venv"
R4_PY="$R4_RUN/venv/bin/python"
"$R4_PY" -m pip install -r cfsd/repro/requirements-cpu.txt -r cfsd/repro/requirements-browser.txt
R4_REPO=https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view.git
git init --bare "$R4_RUN/peers.git"
R4_B=bc5b21b94b1dcf8b485353845413906d14172e02
R4_D=4ad0eb2d528f57125785a9fcdfec70d8d25d2090
R4_E=c76d57e33e624d48c411c906418f6a7aa7287a59
git --git-dir="$R4_RUN/peers.git" fetch --depth=1 --no-tags "$R4_REPO" "$R4_B" "$R4_D" "$R4_E"
for role in B D E; do
  mkdir "$R4_RUN/$role"
done
git --git-dir="$R4_RUN/peers.git" archive "$R4_B" | tar -x -C "$R4_RUN/B"
git --git-dir="$R4_RUN/peers.git" archive "$R4_D" | tar -x -C "$R4_RUN/D"
git --git-dir="$R4_RUN/peers.git" archive "$R4_E" | tar -x -C "$R4_RUN/E"
curl -fLsS --max-filesize 5000000 -o "$R4_RUN/redwood.zip" \
  https://github.com/isl-org/open3d_downloads/releases/download/20220301-data/SampleRedwoodRGBDImages.zip
"$R4_PY" -B -m cfsd.repro.public_rgbd --archive "$R4_RUN/redwood.zip" --output "$R4_RUN/capture"
(cd "$R4_RUN/capture" && sha256sum -c SHA256SUMS --status)
(cd "$R4_RUN/B" && "$R4_PY" -B -m cfsd.sensors build-recording --mode diagnostic \
  --manifest "$R4_RUN/capture/capture.json" --calibration "$R4_RUN/capture/calibration.json" --output "$R4_RUN/rig")
(cd "$R4_RUN/B" && "$R4_PY" -B -m cfsd.sensors validate-recording --data "$R4_RUN/rig")
(cd "$R4_RUN/D" && "$R4_PY" -B -m cfsd.geometry.stream "$R4_RUN/rig/observations.json" \
  "$R4_RUN/d" --camera front --voxel .025)
"$R4_PY" -B -m cfsd.repro.offline prepare --profile small --root "$R4_RUN/a-package"
(cd "$R4_RUN/E" && "$R4_PY" -B -m cfsd.viewer.serve --d-export "$R4_RUN/d" --b-capture "$R4_RUN/rig" \
  --a-package "$R4_RUN/a-package" --offline --inspect > "$R4_RUN/catalog.json")
sha256sum "$R4_RUN/capture/SHA256SUMS" "$R4_RUN/rig/observations.json" "$R4_RUN/d/web/index.json"
```

B 或 E 可以直接复跑到所需阶段。D 只收到 `00000–00003`，评测帧、测试轨迹及随包点云均未提取。标定为发布包的 PrimeSense 内参，深度为毫米光轴 Z，位姿为发布包 `odometry.log` 的相机到世界，转换到项目 FLU 轴。Open3D 代码为 MIT，数据单独登记，原始和衍生媒体仅在私有目录生成。 [Open3D 数据定义及官方校验](https://github.com/isl-org/Open3D/blob/main/cpp/open3d/data/dataset/SampleRedwoodRGBDImages.cpp)

第四轮 B 正式输入已经明确 Redwood 来源是 Augmented ICL-NUIM 的合成室内序列，优先使用正式复跑入口。上表保留首发的历史哈希。 [正式复跑](RUN.md)
