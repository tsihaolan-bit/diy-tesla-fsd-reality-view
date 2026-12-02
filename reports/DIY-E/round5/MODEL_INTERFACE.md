# StreetNVS 与 AnyView-DVS 的 Viewer 旁路

Viewer 接收本地 `--generated-review DIR`，目录内 `generated.json` 声明 `diy-generated-view/1`。同一目录放目标原片、D 的同机位基础投影、旁路 RGB 和有效掩码。入口默认关闭，保留原来的原片、交互地图和历史时间轴。独立目标原片只在评测端挂载。

| 字段 | 验收要求 |
| --- | --- |
| `scene_id`、`input_sha256`、`snapshot_id` | 精确绑定同一场景、录制和 D 截止，真实推理产物需要可比对的 B 录制哈希。 |
| `clock_domain`、`geometry_cutoff_ns`、`target_time_ns` | 同一源时钟。几何截止不晚于目标。界面只在精确目标时刻和对应视角展开。 |
| `projection`、目标相机及帧 ID | `follow`、`side` 或 `bev`，绑定 D 对应 `frame.json` 的 SHA-256，其中有相机 K 和 camera-to-world。目标独立曝光要有各自 ID。 |
| `sources` | 每项含相机 ID、帧 ID、曝光纳秒，必须在 D 因果来源清单内，不能包含目标原片。 |
| `model` | `streetnvs` 固定 `fd002eafa62589bd84d44f87e4fc8461fcec3354`；`anyview-dvs` 固定 `11b7189e81087017265a72777a409896ea9f4098`。声明 `protocol_mock` 或 `inference`，后者还要求权重 SHA-256。 |
| `assets` | `original`、`diy`、`generated`、`valid_mask` 各含相对文件路径与 SHA-256。DIY 像素文件摘要应与 D 相同投影一致，有效掩码单列。 |

界面将协议模拟与推理产物区别标注。出错、超时、关闭、切到其他时刻或视角时移除旁路图像；正在等待的旧请求也会取消。测量可以订阅 `generated_comparison_drawn`、`generated_fallback`。正式录屏仅在已有实际获准模型产物和同输入的纯 DIY 基线时使用模型效果。截图和录屏遵守输入和模型各自的许可。

## CPU 协议复跑

使用第四轮 C 的固定合成评测包，及 D/C 对照使用的逐批缓存。E 构造的两个模型选项复用同一 C mock 以覆盖接口。它不是权重输出。槽 125 与 200 的评测参考是独立侧向相机。真实 AZIMUT-3 的同相机原片和 DIY 投影需另用 `same_camera` 入口。

```bash
V=/workspace/scratch/diy-e-r5
W=/workspace/scratch/diy-e-r4
R=/workspace/scratch/diy-e-r2
python3 -B -m cfsd.viewer.tests.generated_fixture "$W/c-paired/session" \
  "$W/C-next/reports/DIY-C/round4/viewer" "$V/mock-review"
python3 -B -m cfsd.viewer.serve --offline --port 18851 --a-package "$R/a-demo" \
  --live-export "$W/c-paired/session" --generated-review "$V/mock-review"
# 另开终端
DIY_GENERATED_URL=http://127.0.0.1:18851 DIY_GENERATED_OUT="$V/protocol-events.json" \
  node cfsd/viewer/tests/generated.cjs
```

D 已发布 StreetNVS 读取器条件包和 CPU 回读结果。C 提供 AnyView-DVS episode 和相机接口报告。权重、许可和获准 GPU 齐备后，需分别跑两种真实模型，再使用同一场景、相机内参/位姿、目标帧、分辨率与共同有效掩码评估。未生成结果的时刻保留纯 DIY。[D 第一批条件](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/f231fb4182815c5bf82f84d8bf52e11e599b11ab/reports/DIY-D/round5/HANDOFF.md)

C 在 `06d3603b913e3945e58b4c173f49eea7cd27f676` 发布了针对同批 AZIMUT-3 素材的官方 CPU 读取回执。StreetNVS 的 `streetnvs.data.load_sample` 读取 49 帧、832×480，确认目标 RGB 未进入输入。AnyView-DVS 的 `scripts.infer.load_episode`、`reanchor_world2cam` 和 `plucker_video` 读取 41 帧，将 640×480 排成 576×432，报告 246 个射线见证。两个原生窗口长度不同，还需锁定共同目标时刻。C 初次发现 D 的 StreetNVS 条件掩码极性颠倒，保留原包并对修正副本回读，错误像素为 0。此处 Viewer 用自己的白色有效输出掩码语义；没有把原始条件掩码写入图层。[Street CPU 回执](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/06d3603b913e3945e58b4c173f49eea7cd27f676/reports/DIY-C/round5/evidence/street-report.json) · [AnyView CPU 回执](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/06d3603b913e3945e58b4c173f49eea7cd27f676/reports/DIY-C/round5/evidence/any-report.json)
