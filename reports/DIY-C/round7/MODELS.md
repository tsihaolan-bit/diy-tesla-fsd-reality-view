# CAM03 双模型输入与纯 DIY 对照

AnyView-DVS 原版 11b7189e81087017265a72777a409896ea9f4098 的 9 帧和 StreetNVS 原版 fd002eafa62589bd84d44f87e4fc8461fcec3354 的 49 帧已在 CPU 上经各自的正式读取器验证。两个默认包的共同目标是 KITTI Raw 0009 CAM03 实际曝光 4、9、14、19、24、29、34、39、44。它们同时是时间留出和相机留出。其余 40 个 Street 目标为相机留出，部分共享同号 LiDAR。源 CAM02 在每个目标前已就绪；后段源图可被离线整窗方法读取。5.155388179 秒共有窗外的 0、50 不进入模型。G 交接与上游许可见 [模型命令](HANDOFF.md)。

C 重建 B 训练导出 277165c0db827162254a55847ad48a4a0cadc31e 的 41 个建图曝光。训练索引哈希为 1271eccfdeffd3af9a353c37389162560dd0525d00c79cfcde62b4c008200bd1，B 51d306c9edbbcd811ca4d123d21ba2d20f81d299 位姿索引为 6ae0860530f92bd9ed9688ae8159c70de25e90cd256b9a91361c55d27e57c8c8。D c1278eaba2a9e7d1c60f098c93e53b5ca495fa88 追加的独立查询文件 SHA-256 为 1004a9531fc9887d1180b54076239320d65b6fe846e09590fe18432e0590230b。G 准备端不读 CAM03 RGB 或评测深度。C 独立下载原始右图、从同号 Velodyne 投影深度，与 B 的 49 个窗内 RGB 哈希和深度数组逐一比对。B 评测索引 SHA-256 为 985a6ec3428ff6b6fbda8458833e895a2de43000f940df14b13e7b1f9379211d。

| 纯 DIY 对照，9 个共同目标 | 有效测距覆盖 | 光轴 Z MAE | 轮廓 F1 | 运动补偿闪烁 MAE /255 | 可比较的时间对应 |
|---|---:|---:|---:|---:|---:|
| 单次最近源投影 | 6.734% | 1.338 m | 0.3253 | 21.51 | 58 |
| 第六轮历史快照，截止不晚于目标 | 0.363% | 2.025 m | 0.3429 | 16.36 | 13 |
| D 七轮末图，48k，全支持 | 9.470% | 2.797 m | 0.2240 | 40.18 | 659 |
| D 七轮末图，120k，全支持 | 20.811% | 2.935 m | 0.2206 | 46.40 | 1,621 |
| 48k / 120k 的共同像素，48k | 9.187% | 2.848 m | 0.2253 | 40.25 | 640 |
| 同一像素，120k | 9.187% | 2.733 m | 0.2283 | 39.91 | 640 |

全支持误差包含各自新增的困难区域；两档共同有效深度有 15,394 个像素。9 帧中最差是首个目标 0004，48k 在 550 个配对上的 MAE 为 8.484 m，120k 在 1,972 个配对上为 7.420 m。上表末图是回顾性几何。9 帧全图中轮廓取相邻支持像素的水平及垂直灰度变化 ≥20；时间项为真实测距经位姿重投影、前后深度差 ≤max(0.1 m, 2% Z) 时的颜色残差变化。各方法分母详见 JSON。49 帧最近源对照为 6.746% / 1.363 m，历史为 0.418% / 2.145 m。[9 帧投影](evidence/paired-anyview-diy.json) · [时间因果历史](evidence/paired-anyview-history.json) · [48k 共同支持](evidence/paired-fixed-shared.json) · [120k 共同支持](evidence/paired-high-shared.json)

B 的固定 ROI 在原生 1242×375 评分。40 号停车轮廓框上 48k/120k 的各自支持为 1,006/1,437 个，F1 为 0.1610/0.1982；在共同 960 个深度配对上，F1 为 0.1596/0.1563。20 号标牌框固定档无深度配对，高密档 184/870，F1 为 0.0952。杆与路缘框分别为 0/1,002 与 56/1,002，高密档 F1 为 0.2000。这组用融合前 PLY，侧视回归使用量化发布 SPZ，其配对数另列。[框与逐帧计数](evidence/b-rois.json)

AnyView CPU 核对 54 个射线见证，BF16 最大误差 0.001919；Street 的 49 帧未知区域掩码为 0 个错配像素。输入准备分别耗时 1.35 s 与 9.98 s，包约 28.27 MB 与 198.30 MB。9 帧 DIY 评分约 0.85 s，双地图共同支持评分各约 0.9–1.1 s。官方模型均未执行权重推理，生成画质、真实耗时、峰值显存和 4090 可行性待 G 实测。生成视频仅可作为同相机可选 RGB；没有米制深度输出。两组缺权重实测自动保留 DIY 选择与视频原始 SHA，导出的 review.json 中 optional_rgb 和 metric_depth 均为空。[AnyView 原版读取](evidence/paired-anyview-read.json) · [Street 原版读取](evidence/paired-street-read.json) · [AnyView 回退](evidence/anyview-fallback.json) · [Street 回退](evidence/street-fallback.json)

## 独立复跑

从 C 根目录运行，私有 Python 环境沿用第五轮模型依赖。G 包的制作见 HANDOFF.md。以下命令在 C 评测端运行，K 是 B 的 KITTI 0009 根目录、W 是新的工作目录、B7/D6 分别是上述 B 51d306c 与 D 97ef3c48cb1cc4dd1a5719993f14bba46d936777 的源码归档。SIDE 指向侧视一键复跑的工作目录，D7 可设为 "$SIDE/d7"。D7 构建命令使用 9a07e49876101cbbf52f2f5ef5182085baa70940，输出可复用侧视一键复跑的 d7/。B-only 模式的实拍/规划分界和窗口另见 HANDOFF.md。

```bash
mkdir -p "$W"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=
export PYTHONPATH="$B7:$D6${PYTHONPATH:+:$PYTHONPATH}"
python -m cfsd.sensors.kitti_stereo --observed "$K/observed" --temporal "$K/evaluation" --output "$W/evaluation"
(cd "$W/evaluation" && sha256sum --status -c SHA256SUMS)
python -m cfsd.enhance.round7_truth "$K" "$W/independent" reports/DIY-C/round6/evidence/cam03.json
python -m cfsd.enhance.round7_b_eval "$W/evaluation" "$W/truth" --independent "$W/independent"
bash cfsd/enhance/round7_g_inputs.sh "$W/inputs" "$K/observed" anyview "$ANY"
python -m cfsd.enhance.round7_score "$W/inputs/anyview" "$W/truth" "$W/diy.json" diy --roi-file "$W/truth/roi.json"
# D7 is the d7/ output from round7_ghost_replay.sh. Stage just the final snapshot for each offline tier.
for tier in fixed high; do
  src="$D7/high/build/s00040"
  if [ "$tier" = fixed ]; then src="$D7/cutoff-r6/live/build/s00040"; fi
  mkdir -p "$W/$tier/s00040"
  cp "$src"/{source.json,static.ply} "$W/$tier/s00040/"
done
python -m cfsd.enhance.round7_score "$W/inputs/anyview" "$W/truth" "$W/shared-high.json" offline-map --map-dir "$W/high" --common-map "$W/fixed" --roi-file "$W/truth/roi.json"
python -m cfsd.enhance.round7_ghost_cam03 "$W/evaluation" "$D7" "$SIDE/d09" "$W/split-CAM03.json"
```

生成成功时另运行 round7_score 的 generated 模式，传入 G 返回的 GPU 目录。评测器检查视频 SHA、相机、目标帧和窗口身份。实际缺权重命令返回的 AnyView 首项错误为 `FileNotFoundError: missing model files: checkpoints/anyview_dvs_2b.pt, checkpoints/tokenizer.pth, checkpoints/default_text_emb.pt`。Street 同样报告缺少 streetnvs.safetensors 等。访问权重元数据时返回 `URLError: <urlopen error Tunnel connection failed: 403 Forbidden>`。云端没有下载权重。
