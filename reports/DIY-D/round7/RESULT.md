# Agent D · DIY-P0-D-007 v7.0

已交付可直接读取的两档纯几何地图、隔离的 CAM02 训练输入和 G 的限时 4090 命令。KITTI 0009 的 9 个真实 CAM03 留出视角上，抬高点预算使激光有效像素覆盖从 **9.47% 升至 20.81%**。在两档共同覆盖的 15,394 个像素上，深度 MAE 从 **2.848 m 降至 2.733 m**。前车区域仍有较大误差。云端完成纯几何、相机、导出与回放验收；正式训练和硬件渲染由 G 回填。[几何与训练交接](HANDOFF.md) · [逐项实测](measurements.json)

| 固定版本 | SHA |
|---|---|
| 任务 taskD | `5a179700b785ddb30595b23665d8dcf19edd2e12` |
| 开发基线，D 的 R6 截止地图 | `97ef3c48cb1cc4dd1a5719993f14bba46d936777` |
| 首次可跑交接，exec/diy-d-geometry | `9a07e49876101cbbf52f2f5ef5182085baa70940` |
| D 完整评测、双目位姿与四组比较程序 | `c1278eaba2a9e7d1c60f098c93e53b5ca495fa88` |
| B 的 R6 片段、B 的 R7 首份训练 rig、B 的 R7 双目交接 | `38f209164a8915bd48eae9975c00770b5e985218`、`277165c0db827162254a55847ad48a4a0cadc31e`、`51d306c9edbbcd811ca4d123d21ba2d20f81d299` |
| C 的第七轮同视角相机计算、CAM03 短片和真值摘要 | `3a19fa92acd12dbf584ec8e43d0ffe98d0d92e94` |

### 可直接使用与复跑

两份纯几何发布目录各含 static.spz 与 41 帧 timeline.json，可供同视角比较。已从固定镜像新下载小片段运行整条命令，也用现成的 B observed 再运行一次。两次的输入收据、SPZ、时间线与首次交接逐字节相同。只需渲染已有地图时可以跳过建图。[48,000 点目录](geometry-fixed/) · [120,000 点目录](geometry-high/) · [KITTI 许可及署名](KITTI-NOTICE.txt)

在 D 检出根目录，使用全新私有输出目录。几何需 Python、NumPy、Pillow。交叉评测另用本地已有 CPU PyTorch 2.6.0+cpu、OpenCV 5.1.0 和 PyAV 19.0.2。两条脚本按固定 SHA 取 B、C 的只读代码。

```bash
bash cfsd/geometry/round7_prepare.sh /tmp/d7-input
bash cfsd/geometry/round7_verify.sh /tmp/d7-qa /tmp/d7-input/kitti /tmp/d7-input
(cd reports/DIY-D/round7 && sha256sum -c SHA256SUMS)
```

实时地图在 `cutoff-r6/live`，以传感器就绪时刻绑定首、中、末快照 s00000、s00020、s00040。离线包在 `offline-fixed` 和 `offline-high`。每个离线包的静态点都汇集了完整的 41 次建图曝光，早期评测视角可以看到后段观测带来的信息。离线命令没有发布进入实时会话的入口。

### 米制轨迹、输入隔离与原版训练器

真实道路来自 KITTI Raw 2011_09_26_drive_0009_sync，四相机、Velodyne 和 OXTS 共有窗 5.155388179 s。建图只取 CAM02 的 41 次原始曝光及配准的 HDL-64E 稀疏光轴深度，坐标为首个 OXTS 的米制 FLU；采用同索引 OXTS，未做曝光插值或逐点去畸变。两档均为每帧最多 7,000 个测量、7.5 cm 体素、同一融合和逐出规则，仅改变体素容量。较大容量保留更多历史点，融合与逐出使两档不保证逐点嵌套。静态层缺逐物体轨迹标注，可包含运动车辆残影。

B 建图目录索引为 `d6c0684354e2ee4b7bb3bb1a64e1a870dec5383997e394a2f90d52758d49cfba`。D 实跑 B 的 R7 训练包并验证全部文件，索引为 `1271eccfdeffd3af9a353c37389162560dd0525d00c79cfcde62b4c008200bd1`。两组 41 张 PNG、时刻、相机安装外参和米制轨迹完全匹配。D 将 B 的整数像素中心换为光栅器边缘坐标，在主点两轴各加 0.5。原版 load_rig 与训练器 inv_T 对 9,053 个激光深度样本的最大像素误差为 0.00002464 px，最大光轴深度差 0.00000471 m；这是坐标链一致性检验，无独立轨迹真值。[逐帧原片 SHA](input-fixed.json) · [B 官方训练交接](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/277165c0db827162254a55847ad48a4a0cadc31e/reports/DIY-B/round7/HANDOFF.md)

R6 快照时间线只含当前帧，静态包只有 xyz、rgb、w、sigma。独立训练包补入完整 41 帧位姿和 voxel=0.075 m。原版 load_views 在 CPU 实际读出 41 张 621×188 图；原版 ego_masks 在此分辨率投影出 23,272 个自车遮罩像素。路面高度由同期近车激光回波的世界 Z 低分位估计。训练包共 35,940,778 / 37,892,348 字节，含原片。训练机只需对应 offline 包和代码。时间留出、CAM03、其深度及裁切区域都在封存训练包后独立评测。[相机与导出实测](probe.json)

| 离线预算 | 初始化 NPZ 字节 | 纯几何 SPZ 字节 | SPZ SHA-256 |
|---|---:|---:|---|
| 48,000 | 913,228 | 383,195 | `2360010c5c82a209eb8491a51c1ef109c6930ea07378515ceacf4f23a3b4a3b6` |
| 120,000 | 2,281,228 | 966,758 | `9f408d6a482e2beb9f006a237462c761739efcdfaea5365d5e11a2c5985454f3` |

原版 tools/export_web3d.py 的 trained 分支已在 CPU 实跑。给 3 个已知位置设置不同三轴尺度、四元数和 opacity，经原版裁剪、Morton 重排、SPZ 编码后，按解码位置逐点对应。最大尺度相对误差 2.913%，四元数 xyz 分量误差 0.003922，opacity 误差 0.001569，均在编码量化范围内。这 3 点只用于格式验收。真实训练后 NPZ、经尺度／自车走廊裁剪的 SPZ 大小和最终点数待 G 实测。[探针结果](probe.json) · [两档完整输入输出指纹](input-high.json)

### 同视角纯几何结果

B 的 R6 时间留出索引为 `f5bae12c617ef7e9d64142a470ebad7d54cfba3fc9a8998f60bd7d78dd5cbdea`。D 调用 C 固定的第七轮相机计算，使用相同的 CAM03 短片时刻 4、9、14、19、24、29、34、39、44。9 张右原片逐一匹配 B 和 C 的 SHA，各帧右侧投影深度也匹配 C。D 另实跑 B 的姿态专用入口，复现 41 个查询、39 个严格窗内的同期建图编号，索引为 `6ae0860530f92bd9ed9688ae8159c70de25e90cd256b9a91361c55d27e57c8c8`。这 39 个编号和 9 个时间留出用途不同。[B 运行结果](b-targets.json) · [C 固定的短片](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/3a19fa92acd12dbf584ec8e43d0ffe98d0d92e94/reports/DIY-C/round7/HANDOFF.md)

CPU 采用一像素最近点 Z-buffer，以原始米制点和颜色投影，不填洞。覆盖率分母是目标帧有激光深度的像素。共同支持指两档都有投影且有真值。RGB 误差是每通道 0–255 绝对误差；深度是沿相机光轴的米。不同支持集上的 MAE 受可见像素组成影响。

| 目标 | 激光有效像素 | 支持像素，48k → 120k | 覆盖率 | 各自支持深度 MAE，m | 共同支持深度 MAE，m | 共同支持 RGB MAE |
|---|---:|---:|---:|---:|---:|---:|
| CAM02，10 帧 | 184,133 | 16,437 → 36,093 | 8.93% → 19.60% | 2.674 → 2.813 | 2.724 → 2.617 | 36.53 → 35.08 |
| CAM03，9 帧 | 167,557 | 15,868 → 34,871 | 9.47% → 20.81% | 2.797 → 2.935 | 2.848 → 2.733 | 37.51 → 35.98 |

**前车与细杆。** CAM02 留出帧 34 手工标记右前方蓝色车与路边细杆的同视角矩形。车辆区域中，预测比真值近超过 1 m 的比例在各自有效投影中从 7.24% 增至 13.27%，深度 MAE 从 5.35 增至 6.09 m；这是前景残影的代理量，区域包含背景，缺乏运动标注。细杆区域的 93 个激光有效像素仅支持 20 → 31 个，深度 MAE 为 10.14 → 8.21 m，仍有明显空洞。结果限此单帧区域，不能据此断言训练已去鬼影或恢复细结构。[同视角局部图，黑色为投影空洞](frame34-rois.png) · [区域、目标与像素计数](measurements.json)

### 时延与截止地图回归

重新运行 R6 私有 CPU Chromium 软件 WebGL 回放，使用 A `7a0fb763211df4ecdb57269798989a75377a6771`、B `38f209164a8915bd48eae9975c00770b5e985218` 与 E `77ef8577551aafff98ece7505a8d54e1e36a2731`。使用既有 AZIMUT 室内机器人 30 秒输入，和 5.155 秒 KITTI 真实道路分别报告。两次零交互到达实际原片 az3-0246，末帧几何读回均有 8,979 个变化像素，原片 RGBA 哈希相同。每档本轮各跑一次；该时延包含软件渲染和 CPU 争用。

| 单向注入延迟 | B 开始回放到末帧可见 | D 末批清空 | D 最后确认到浏览器可见 |
|---|---:|---:|---:|
| 0 ms | 46.368 s | 0.280 s | 16.094 s |
| 2,000 ms | 42.449 s | 0.239 s | 10.214 s |

0 ms 回放的 491 个历史发布文件与 R6 固定基线相同；2,000 ms 同样逐一通过，两次树摘要相同。KITTI 新复跑的 149 个历史文件也匹配原发布。30 秒采集完成后还有显示尾延迟。[浏览器证据](display.json) · [0 ms 历史](history-0.json) · [2,000 ms 历史](history-2000.json) · [KITTI 历史](history-kitti.json)

```bash
# AZ 指向 B 的 30 秒 AZIMUT observed；JS 指向 A 的私有离线 node_modules。
for delay in 0 2000; do
  bash cfsd/geometry/round6_browser.sh "$AZ" "/tmp/d7-browser-$delay" "$JS" "$delay" || exit 1
done
python -Bm cfsd.geometry.tests.round6_display /tmp/d7-display.json /tmp/d7-browser-{0,2000}
python -Bm unittest discover -s cfsd/geometry/tests -p 'test_*.py'
```

### 未通过项、G 交接与保护核查

- **待 G 的指定 4090。** 两档均 1,500 步，各限时 30 分钟，原版 `--kind rig --rounds 0`。37 张 CAM02 做梯度、4 张做内部监测，内部测试帧参与过种子地图。SegFormer B3 只做遮罩；未调用 Difix 或生成伪视图。训练墙钟、PyTorch 峰值显存、训练后字节／点数、同预算优化收益、前车及细杆的训练后表现和硬件视频均未测。G 按固定相机输出 48k/120k 初始和训练后四组。共同支持 PSNR 与深度用于区分加点与拟合收益；同预算训练会同时改变几何与外观。GPU 不可用时直接读取已发布的纯几何。四组计分器另用解析 CPU 小样核对，单个共同像素的预期 28.1308 dB、2 m 均匹配。[命令、资源、输出与回退](HANDOFF.md)
- **实测拒绝路径。** `python -m cfsd.geometry.round7_rig "$K/evaluation" "$SNAPSHOT" "$NEW"` 返回 `ValueError: expected B round 6 KITTI 0009 observed-only index`。在 CPU 以 `CUDA_VISIBLE_DEVICES= python -m cfsd.geometry.round7_train "$FIXED" "$NEW"` 运行，返回 `RuntimeError: requires G's designated RTX 4090`。云端查询 SegFormer 来源修订 `curl -fsSL --max-time 12 https://huggingface.co/api/models/nvidia/segformer-b3-finetuned-ade-512-512` 返回 `curl: (22) The requested URL returned error: 403`；G 的命令使用本地缓存并记录实际修订与依赖，两个预算应使用相同修订。本轮未下载模型。
- **分支及环境。** R7 首次交接增加适配、命令和两套地图，第二笔增加实测与计分，末笔补报告和清单。相对 R6 基线的完整 diff 全是两个授权目录中的新增文件，无文件删除或合并。第二笔修改了本轮初版文件的格式、训练包校验与交接说明。D 仅推送 `exec/diy-d-geometry`。冻结底座／远端 main 为 `f85a15bfb09632c1699358f60fde584cc8795bbe`；原 trainer、exporter、rig loader 的 Git blob 分别为 `46d735e95bad2949cb0523881f6a7a48750489b4`、`d9149d98eea82f4ed431038cb534d2be1e04eefe`、`5fc6485d8211aeb688693899521433f8b022fe3e`。只读 Challenger_localVLM、localplanner、原 NVS-D 检出 HEAD 分别为 `51e79aa6a22c41a235eb5aaa765491e65f0dc685`、`0e1fd0fff12f9fff7d55b174efd88a19e0cb7487`、`8cdcacfd565d48ca2f9e48249c805174a64095dc`。数据和真值保存在私有临时目录，依赖沿用既有 CPU 环境，16 个既有几何测试通过。清单记录本轮代码及交付物 SHA-256。
