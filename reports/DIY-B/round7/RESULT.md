[KITTI 0011 一秒延迟同机位成片（MP4）](kitti0011/kitti0011-delay-1s.mp4) · [素材、计时与复跑](kitti0011/README.md)

# DIY-P0-B-007 · Agent B 第七轮

v7.10 交付使用公开 KITTI Raw 0011 的彩色、灰度双目、Velodyne 和 OXTS。61 帧对应 6.314 秒原速视频，两栏同刻同机位。右侧传感器晚到 1 秒，前 10 帧等待，第 11 帧开始读取历史观测。从当前自车位置看过去，到约 3.1 秒近处路面已经出现，前方路面和右侧路缘仍缺一部分。云端 Xeon Platinum 8573C 两线程，成功路径数据封装加渲染编码耗时 794.03 秒，计入第一次中止和重试的端到端墙钟时间为 1151.75 秒。任务 `3e40cc9`，接续成果 `d1ba4fd`。

按本轮直接领取的 v7.0 和用户指定的 v7.1 追加项交付。任务提交分别为 `ebafe7939dab63817ba4f2a82470198e1d4a2b71` 与 `20e5690a8ea8e46205b93911b4b310eed04b187c`，开发和审计基线 `38f209164a8915bd48eae9975c00770b5e985218`，成果分支 `exec/diy-b-sensors`。首次可运行交接为 `277165c0db827162254a55847ad48a4a0cadc31e`，双目交接为 `51d306c9edbbcd811ca4d123d21ba2d20f81d299`。执行使用私有云端 CPU 和软件 WebGL。

## 双目与独立公路

- 固定 KITTI Raw 0009 的 CAM02 建图 41 帧、CAM03 实拍 51 帧、CAM02 时间留出 10 帧和三处右图原生裁切。严格共有窗为 **5.155388179 s**，包含 49 对曝光。CAM03 比 CAM02 早 0.395520–0.617728 ms，左右原图为 1242×375。双目相对平移约 `[-0.532712, 0.002753, -0.000016] m`，基线 **0.532719 m**。两侧 K 为 `fx=fy=721.5377, cx=609.5593, cy=172.854`，位姿使用同号 OXTS，共享米制 FLU 世界与光学 RDF 轴。
- 左视图为每帧 **16,529–19,555** 个 Velodyne 实测支持像素，右视图 **16,639–19,985** 个，右图正深度 **2.050–79.684 m**。51 帧共标记 25,326 个右可见左视野外像素与 1,472 个较近左回波遮挡的候选像素。这是稀疏实测支持。没有 LiDAR 证据及深度竞争接近的区域保持未知。
- 训练仅含 41 张 CAM02、K 与位姿。独立 pose-only 清单没有 RGB 或时间留出数据。右图像素、裁切和 10 张时间留出在 C/A 私有评测包中。两种原版 Rig 的 K 分别在原生整数（`run.py`）和半整数（`train_gs.py`）像素中心定义。KITTI 数据及派生媒体遵循 CC BY-NC-SA 3.0。复跑和私有路径见 [HANDOFF.md](HANDOFF.md) · [文件指纹](KITTI-HASHES.json) · [KITTI 官方条款](https://www.cvlibs.net/datasets/kitti/)
- 独立真实公路使用 comma.ai 的 I-280 官方样例。实跑 200 张 1164×874 前向 EON，跨度 **19.899721 s**，已处理的 INS/GNSS/视觉融合轨迹长 **375.26 m**。相机 K 为发布方标称参数，数据含原始画面和米制位姿。数据无同步第二相机或测距深度。单样例及四个位姿数组 **37,597,866 字节**，许可 MIT。 [下载与复跑](HANDOFF.md#独立公路片段) · [源与输出 SHA-256](evidence/comma-highway.json) · [发布方数据卡](https://huggingface.co/datasets/commaai/comma2k19)

## 实际联调

| 固定对象 | 共享输入与实测 |
|---|---|
| D `9a07e49876101cbbf52f2f5ef5182085baa70940` | KITTI 观测索引 `d6c0684354e2ee4b7bb3bb1a64e1a870dec5383997e394a2f90d52758d49cfba`。41 帧跑通 48,000/120,000 点原版 Rig、静态初始化和导出，两档分别检查 9,053 个坐标，最大像素误差 0.00002464 px |
| C `3a19fa92acd12dbf584ec8e43d0ffe98d0d92e94` | 同一个 B 源及 B 实拍评测索引 `985a6ec3428ff6b6fbda8458833e895a2de43000f940df14b13e7b1f9379211d`。**49** 个 CAM03 时刻曝光和 K 一致，位姿最大元素差 `7.11e-15`。CPU 实跑 9 帧 AnyView 和 49 帧 StreetNVS 输入及几何回退 |
| A `676a9931a360d4a5451c441d6aac95606b6ccfe6`、D `9a07e49876101cbbf52f2f5ef5182085baa70940`、E `06f8f31fb73c824fda8b5c2ec05ac6bbbf784895` | 30 秒室内 AZIMUT-3 与真实道路分开报告。B 输入索引 `5367977d486ac351f7e0aa64d6baf882482dd498ec98e7114735fb98ba3bee58`。2 秒单向延迟下 198 批全部可读且无重复，中位延迟 **2000.58 ms**，末帧首次自动显示在 **42.785 s**。复查 7 份历史 SPZ，回看 `az3-0170` 并恢复末帧 `az3-0246` |
| D `e42156fbdf9e6289bc2487bb76687cdf4531e3c4`、E `ca6fdeb7ffe2ec30003b12b07c47306160c28bdf` | KITTI 04 和 Raw 0009 侧视代理均通过单份、连续、历史返回像素对照。D 分层后，04 末帧历史车尾匹配从 **1,777 降为 57**，当前车保持 **394/394**，背景从 **15,554 增至 16,018**。0009 固定预算末帧背景保持 8,661，当前车恢复 139/155。 [同机位截图、哈希与命令](SIDE.md) |

[跨组输出证据](evidence/cross-team.json) · [30 秒延迟证据](evidence/replay-2000.json) · [历史证据](evidence/replay-history.json)

```bash
w=$(mktemp -d)
python -B -m cfsd.sensors.robot_capture --output "$w/az3"
bash reports/DIY-B/round7/replay_check.sh "$w/az3/observed" "$w/replay" "$E_NODE_MODULES"
```

## 原版 Rig 的 CPU 实跑

已按任务单 v7.2 的兼容验证，用原版 `run.py rig` 及原版 `tools/export_web3d.py` 跑通同一份 CAM02 的实测 Velodyne 缓存。测量缓存独立于原版 Depth Pro 2 推理。离线 CPU 运行 **15.04 s**，进程峰值 **510,132 KiB**，输出 41 帧、262,866 个融合点、48,000 个导出 SPZ 点。该时间与上面的 30 秒实时回归分别计量。缓存约 133.7 MB，Rig 约 34.6 MB。原版冷启动 3 帧能读入 Rig，随后因私有环境缺少 `depth_pro_2` 而退出。 [原版实测与文件指纹](evidence/original-cpu.json)

```bash
# 在 B 的仓库根目录运行。w/kitti 由 HANDOFF.md 中的命令生成。
mkdir "$w/author"
git archive 38f209164a8915bd48eae9975c00770b5e985218 run.py rv tools/export_web3d.py | tar -xC "$w/author"
export CUDA_VISIBLE_DEVICES= OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
python -B -m cfsd.sensors.kitti_training --observed "$w/kitti/observed" --output "$w/run-rig" --pixel-center integer
PYTHONPATH="$w/author:$PWD" python -B -m cfsd.sensors.kitti_run_cache --observed "$w/kitti/observed" \
  --rig "$w/run-rig" --output "$w/measured-cache"
(cd "$w/author" && python -B run.py rig --rig "$w/run-rig" --out "$w/run" --bundle "$w/bundle" \
  --cache "$w/measured-cache" --device cpu --fuse-device cpu --model S --depth-w 1242 \
  --live none --static points --render points --memory fuse --W 640 --H 360 --insets 0 --interp 1 \
  --label 'KITTI CAM02 measured Velodyne cache')
(cd "$w/author" && python -B tools/export_web3d.py "$w/bundle" "$w/web" --max-static 48000)
```

## 失败项与边界

- 冷缓存复跑用相同 `run.py rig` 参数改为 `--frames 3 --cache "$w/cold"`。原始错误 `ModuleNotFoundError: No module named 'depth_pro_2'`。同一个原版程序以实测缓存运行，使用默认 `--memory newest` 时生成视频且静态归档为零。指定原版 `--memory fuse` 后得到上述完整输出。
- 深度模型、3DGS 训练、两模型推理、4090 实机和 G 原始录像均未实测。G 画面的场景、快照及姿态尚未取得，云端定位结果仅覆盖两段 KITTI。
- KITTI 官方长片和 KITScenes 样例受当前网络限制。复跑 `curl -fsSL --range 0-4095 https://s3.eu-central-1.amazonaws.com/avg-kitti/raw_data/2011_09_26_drive_0013/2011_09_26_drive_0013_sync.zip` 或 `curl -fsSL https://huggingface.co/api/datasets/KIT-MRT/KITScenes-Multimodal-Sample` 得到 `curl: (22) The requested URL returned error: 403`。本轮独立的 comma2k19 路段由官方 GitHub 样例恢复，已验证完整开源片段及位姿。
- D 最初用上一轮的不同点预算快照试跑，原始错误为 `ValueError: R6 map initializer differs from fixed point budget`。重新用 D 固定脚本和同一份观测生成两档快照后通过。C 的独立输入命令首次缺 D 模块，收到 `ModuleNotFoundError: No module named 'cfsd.geometry'`，补齐 C 任务脚本指定的固定 D 归档后两档均通过。

## 审计

传感器单元测试 40/40。冻结底座校验 251/251。只向 `exec/diy-b-sensors` 追加提交，范围为 `cfsd/sensors/` 和 `reports/DIY-B/round7/`，历史报告保留，无合并。main 冻结提交 `f85a15bfb09632c1699358f60fde584cc8795bbe`。只读仓库 Challenger_localVLM `51e79aa6a22c41a235eb5aaa765491e65f0dc685`、localplanner `0e1fd0fff12f9fff7d55b174efd88a19e0cb7487`、StreetNVS `fd002eafa62589bd84d44f87e4fc8461fcec3354`，工作树均干净。源数据、缓存、原始地图、完整 MP4 在私有目录 `/workspace/scratch/diy-b-round7`，审计文件含 SHA-256。 [证据完整性清单](evidence/SHA256SUMS)

## v7.3 作者原版复现

按固定 v7.3 执行的作者 Pittsburgh Way A、Way B 核对、失败原文和单场景交接见 [v7.3 结果](v73/RESULT.md)。
