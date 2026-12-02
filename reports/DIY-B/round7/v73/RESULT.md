# DIY-P0-B-007 v7.3 · 作者原版 Pittsburgh

Agent B。任务提交 `42043228237f384494092079b8f0d61b6569a172`，审核基线 `38f209164a8915bd48eae9975c00770b5e985218`，成果分支 `exec/diy-b-sensors`。在私有云端 CPU 以 detached HEAD 检出独立的作者仓库 `faceninjahq/diy-tesla-fsd-reality-view`，核对 `f85a15bfb09632c1699358f60fde584cc8795bbe`，检出前后 Git 工作树为空。此前自研成果保存在 `68b23f033cb7a7f611b20634dc1c7fb1477e5c50`。执行按用户指定 v7.3，期间 taskB 已发布 v7.5。 [固定任务](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/42043228237f384494092079b8f0d61b6569a172/tasks/TASK.md) · [作者固定复现说明](https://github.com/faceninjahq/diy-tesla-fsd-reality-view/blob/f85a15bfb09632c1699358f60fde584cc8795bbe/REPRODUCE.md)

## Way A · 官方成品，录屏待通

FaceNinja Lab 的 “Open the 3D viewer” 指向 `/diy-tesla-fsd-reality-view/v1/viewer3d.html?d=scenes/pittsburgh`，与作者 README 的 Pittsburgh Strip District 一致。作者页面写明完整场景约 55 MB。源码文档列出静态 ZIP 和 `SHA256SUMS.txt`，公开 Hugging Face 的固定树只列出权重、标签和许可，GitHub 发布 API 返回 0 条。已核到作者成品直链，静态 ZIP 的作者校验和与本地副本均未取得。 [作者 Lab](https://faceninja.net/lab/diy-tesla-fsd-reality-view/) · [官方 Viewer](https://lab-3d.faceninja.net/diy-tesla-fsd-reality-view/v1/viewer3d.html?d=scenes%2Fpittsburgh) · [作者权重发布树](https://huggingface.co/faceninjahq/diy-tesla-fsd-reality-view/tree/fc81b742008feaef0c323a86956517e2363ab909)

实际打开时，Chrome 在页面加载阶段报 `net::ERR_TUNNEL_CONNECTION_FAILED`，下方第一条命令退出 22，原始错误为 `curl: (22) The requested URL returned error: 403`。运行实例的受限出站规则保持生效。只申请官方 Viewer 域名后，Cloud 返回 `The published configuration does not allow this network access.`。场景尚未渲染，因此没有首段实际操作 MP4。

```bash
curl -fsSL --max-time 12 'https://lab-3d.faceninja.net/diy-tesla-fsd-reality-view/v1/viewer3d.html?d=scenes%2Fpittsburgh&play=0'
```

录屏复用 D 的固定命令与原版控件。两遍固定全图、1280×720、DPR 1、跟车初始姿态，播放后暂停在 8 秒，录跟车、俯视、回到跟车。D 的录屏器 `--help` 在本环境 Playwright 1.62.0 已验证。官方站点连通或取得可核验的站点 ZIP 后，从 B 检出运行，先创建独立目录 `w=$(mktemp -d)` 和 `mkdir "$w/D"`，再获取固定 D 提交。 [固定录屏脚本](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/94a4f88c50db2202fc04ac2d46a81b2b41d08d98/reports/DIY-D/round7/original/record.py)

```bash
git fetch --no-tags origin 94a4f88c50db2202fc04ac2d46a81b2b41d08d98
git archive 94a4f88c50db2202fc04ac2d46a81b2b41d08d98 reports/DIY-D/round7/original | tar -xC "$w/D"
p="$w/D/reports/DIY-D/round7/original/record.py"
# 作者公开 Viewer 可达时
python -B "$p" https://lab-3d.faceninja.net/diy-tesla-fsd-reality-view/v1/viewer3d.html scenes/pittsburgh "$w/take-A" --chromium /usr/bin/chromium
# 作者发布包在独立目录时，先按官方清单校验并启动原版
set -o pipefail
grep -E ' [ *]diy-tesla-fsd-reality-view-site\.zip$' SHA256SUMS.txt | sha256sum -c -
unzip diy-tesla-fsd-reality-view-site.zip -d "$w/playback"
python -m http.server 8798 --bind 127.0.0.1 --directory "$w/playback/site"
# 另一终端
python -B "$p" http://127.0.0.1:8798/viewer3d.html scenes/pittsburgh "$w/take-A" --chromium /usr/bin/chromium
```

## Way B · G 的同源资料清单

数据为 Argoverse 2 Sensor val，Pittsburgh Strip District，log `04994d08-156c-3018-9717-ba0e29be8153`。七路相机为 `ring_front_center`、`ring_front_right`、`ring_side_right`、`ring_rear_right`、`ring_rear_left`、`ring_side_left`、`ring_front_left`。作者读取 `calibration/intrinsics.feather`、`calibration/egovehicle_SE3_sensor.feather` 和 `city_SE3_egovehicle.feather`。源图按文件名读取纳秒曝光，以中心前相机配对其余六路，作者阈值为 30 ms。位姿为城市坐标的车体米制位姿，作者读取器减去首姿态原点，线性插值平移，并取最近姿态旋转。数据和派生场景 CC BY-NC-SA 4.0。 [AV2 Sensor 官方说明](https://argoverse.github.io/user-guide/datasets/sensor.html) · [许可](https://argoverse.github.io/user-guide/terms_and_conditions.html)

G 的原生路径为 `$RV_HOME/data/av2/04994d08-156c-3018-9717-ba0e29be8153`。以下仅获取同一 log 的七路 JPEG、两份标定和一份位姿表，保持原生目录层次，省去地图、LiDAR 扫描和其他日志。作者获取脚本估计每段小于 1 GB。该日志的精确字节数、实测帧数、曝光窗和逐文件哈希待实际下载后由本组校验入口给出。

```bash
id=04994d08-156c-3018-9717-ba0e29be8153
src="$RV_HOME/data/av2/$id"
aws s3 sync "s3://argoverse/datasets/av2/sensor/val/$id/" "$src" --no-sign-request \
  --exclude '*' --include 'sensors/cameras/ring_*/*.jpg' \
  --include 'calibration/intrinsics.feather' \
  --include 'calibration/egovehicle_SE3_sensor.feather' \
  --include 'city_SE3_egovehicle.feather'
python -B reports/DIY-B/round7/v73/verify_av2.py "$w/author" "$src" "$w/av2-verified"
(cd "$src" && sha256sum -c "$w/av2-verified/SHA256SUMS")
```

作者 Hugging Face 固定提交 `fc81b742008feaef0c323a86956517e2363ab909` 的 LFS 指纹与字节数已逐项读出。以下为发布方元数据，本环境未下载权重。按作者条款，Difix 和 neural fixer 用于非商业研究或评估。车辆模板许可和 ego 模型出处见作者 NOTICE。 [固定权重与许可](https://huggingface.co/faceninjahq/diy-tesla-fsd-reality-view/commit/fc81b742008feaef0c323a86956517e2363ab909) · [校验文件](WEIGHTS.sha256)

| 发布文件 | 字节数 |
|---|---:|
| `weights/difix_ft.pt` | 1,733,069,259 |
| `weights/nf.pt` | 12,523,253 |
| `weights/car_mesh.npz` | 5,330,066 |
| `weights/traffic_mesh.npz` | 7,621,162 |

保留 `labels/labels_a.json`、`labels/labels_b.json`、`labels/labels_z_check.json` 供作者 Pittsburgh 车辆核验。权重文件下载后，在保留原相对目录的发布副本执行 `sha256sum -c "$B_CHECKOUT/reports/DIY-B/round7/v73/WEIGHTS.sha256"`。

### 原版阶段与实测阻塞

- **原料下载**。AV2 S3 前缀读取与 Hugging Face 请求分别退出 22，原始错误均为 `curl: (22) The requested URL returned error: 403`。实测命令见下方。
- **原版深度、分割、融合入口**。原版 `run.py av2` 首次在 Feather import 报 `ImportError: Missing optional dependency 'pyarrow'.  Use pip or conda to install pyarrow.`。在本任务私有目录加入 `pyarrow==21.0.0` 并复跑，实际到达 `rv/sources.py:170`，报 `FileNotFoundError: [Errno 2] No such file or directory: '/workspace/scratch/diy-b-v73/rvhome/data/av2/04994d08-156c-3018-9717-ba0e29be8153/calibration/intrinsics.feather'`。
- **训练地图和展示**。原版参数来自 `scripts/stage2_display.sh`。G 在已分配 GPU 上继续跑作者 Depth Pro 2-L、YOLO、GSplat、30,000 步和两轮 Difix，之后用作者跟踪、标注核验、清理和 `tools/export_web3d.py`。同镜头 Way B 应从这个训练地图导出，再执行同一录屏脚本。该阶段未运行，当前 CPU PyTorch 的 `torch.cuda.is_available()` 为 `False`，设备数为 0。
- **实时 fixer**。作者 `scripts/pod_live.sh` / `rt/server.py` 加载已发布权重后单独录制与计量。静态浏览器地图的录屏和 GPU fixer 的结果各自验收。当前没有可比较的重建视频。 [原版命令分阶段交接](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/94a4f88c50db2202fc04ac2d46a81b2b41d08d98/reports/DIY-D/round7/original/WAY-B.md)

```bash
w=/workspace/scratch/diy-b-v73
id=04994d08-156c-3018-9717-ba0e29be8153
curl -fsS --max-time 12 "https://argoverse.s3.amazonaws.com/?list-type=2&prefix=datasets%2Fav2%2Fsensor%2Fval%2F${id}%2F&max-keys=1"
curl -fsSL --max-time 12 'https://huggingface.co/faceninjahq/diy-tesla-fsd-reality-view/raw/fc81b742008feaef0c323a86956517e2363ab909/SHA256SUMS.txt'
curl -fsSI --max-time 12 'https://huggingface.co/faceninjahq/diy-tesla-fsd-reality-view/resolve/fc81b742008feaef0c323a86956517e2363ab909/weights/nf.pt'
cd "$w/author"
env PYTHONPATH="$w/deps" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 HF_HUB_OFFLINE=1 \
  /workspace/scratch/nvs-b-loader-env/bin/python -B run.py av2 --log "$w/rvhome/data/av2/$id" \
    --model L --depth-w 1024 --max-depth 35 --fuse-device cuda --static gs --memory fuse \
    --segment 1 --live objects --voxel .08 --views none \
    --bundle "$w/bundles/av2-04994d08" --out "$w/out"
```

## 审计

作者工作树保持空。冻结底座 251/251 校验通过。v7.3 只追加报告、发布方权重指纹和调用原版读取器的输入核验工具。私有新增依赖在 `/workspace/scratch/diy-b-v73/deps`。主线 `f85a15bfb09632c1699358f60fde584cc8795bbe` 及原项目只读。原有 KITTI 及侧视记录保存在其固定提交。
