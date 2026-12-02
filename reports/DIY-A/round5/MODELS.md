# 后续模型的共同输入合同

纯 DIY 使用 B 建图隔离目录。AnyView-DVS 读同一 30 秒机器人记录，其中每个目标都选它之前最近的建图曝光。目标曝光的 K、原始时间戳和 camera-to-world 位姿提供给生成约定，目标 RGB、深度和掩码保留在 C 评测分区。两种模型原生长度不同，AnyView-DVS使用 41 个目标时刻，StreetNVS 支持 49 或 81。共同候选集合为前 41 个目标时刻，另 8 个是 StreetNVS 49 帧方案的额外上下文。后续正式配对还要统一实际目标路径和曝光。整段生成可能利用同一输入序列的后续曝光，云端联调采用离线对照口径。

| 方法 | 云端检验与边界 | 后续需要 |
| --- | --- | --- |
| 纯 DIY | B 真实 OpenNI RGB-D、轮式里程计和头部 TF 输入；D 出 SPZ/PLY；E 实际显示支持范围。 | 同相机、同时刻的留出图像和 D 支持，不用生成结果确认空区域。 |
| StreetNVS | 项目 fork 固定 `fd002eafa62589bd84d44f87e4fc8461fcec3354`，CPU 检查原生条件表、49 帧、K/外参和掩码。D 有合成与实录条件试件，早期合成包掩码反向，后续包按黑色已观测修正。 | 统一 A 的目标序列与 D 的参考条件，确认模型权重和原始媒体用途，再在获准 GPU 验证。 |
| AnyView-DVS | 固定 `11b7189e81087017265a72777a409896ea9f4098`，准备真实机器人 41 张输入和源/目标相机，CPU 跑官方读取和 Plücker 射线。 | 核对权重 SHA、许可、显存和输出尺寸，获准后跑 tokenizer 与推理。上游记录 41 帧 576 栅格约 7 GB 显存。 |

未来每张可选生成图需要记录目标时刻、同源观察截止、源和目标相机、模型/权重 SHA、配置、输出像素及有效掩码哈希。生成结果层只提供视觉比较，纯 DIY 的地图、传感器原片与未观察区域保持独立。StreetNVS fork 核心是 Apache-2.0，预处理和权重各有第三方条款。AnyView-DVS 代码 CC BY-NC 4.0，权重衍自 Cosmos 的 NVIDIA Open Model License，像素条款仍依来源数据。 [StreetNVS](https://github.com/tsihaolan-bit/StreetNVS/tree/fd002eafa62589bd84d44f87e4fc8461fcec3354) · [AnyView-DVS](https://github.com/TRI-ML/AnyView-DVS/tree/11b7189e81087017265a72777a409896ea9f4098)

使用 [复跑页](RUN.md) 的环境和机器人输入。以下只验证 CPU 读取，不请求模型权重。

```bash
"$R5_PY" -B -m cfsd.repro.model_inputs --robot "$R5/robot" --out "$R5/model-inputs"
"$R5_PY" -m pip install --target "$R5/model-cpu" --index-url https://download.pytorch.org/whl/cpu torch==2.9.1
"$R5_PY" -m pip install --target "$R5/media-cpu" av==16.1.0 imageio==2.37.2 imageio-ffmpeg==0.6.0
export PYTHONPATH="$R5/model-cpu:$R5/media-cpu"
git init "$R5/anyview"
git -C "$R5/anyview" fetch --depth=1 https://github.com/TRI-ML/AnyView-DVS 11b7189e81087017265a72777a409896ea9f4098
git -C "$R5/anyview" switch --detach FETCH_HEAD
git init "$R5/street"
git -C "$R5/street" fetch --depth=1 https://github.com/tsihaolan-bit/StreetNVS fd002eafa62589bd84d44f87e4fc8461fcec3354
git -C "$R5/street" switch --detach FETCH_HEAD
git --git-dir="$R5/peers.git" show "$R5_D:reports/DIY-D/round5/street-conditions.zip" > "$R5/street.zip"
unzip -q "$R5/street.zip" -d "$R5/street-input"
"$R5_PY" -B -m cfsd.repro.model_cpu AnyView-DVS --upstream "$R5/anyview" --assets "$R5/model-inputs/anyview" \
  --out "$R5/anyview-cpu.json"
"$R5_PY" -B -m cfsd.repro.model_cpu StreetNVS --upstream "$R5/street" --assets "$R5/street-input" \
  --out "$R5/street-cpu.json"
```
