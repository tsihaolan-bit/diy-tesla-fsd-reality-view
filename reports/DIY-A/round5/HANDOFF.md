# DIY-P0-A-005 · 首份 CPU 可视产物

原版 DIY 程序合成街道的 60 帧轻量档已用软件 WebGL 实际操作录屏。原版相机跟随、历史跳转、播放暂停和俯视均从实际页面操作产生。场景使用 55,000 个静态点与最多每帧 3,000 个动态点。视频仅作原版观感参照，各数据组在同一输入上单独评估。 [H.264 MP4](video/original-diy-lite.mp4) · [浏览器记录](evidence/original-diy-lite.json)

视频 SHA-256 为 `8bc6911e19cc6051fd84246fad85f1b80060bb5fffd4208549ce829d5d01b634`。本地依赖按 A 已有锁定清单核验。代码和程序合成场景按项目 Apache-2.0，前端依赖见既有许可旁注。 [许可](../../../cfsd/repro/NOTICE.md)

在本分支根目录准备私有 Python 环境及系统 Chromium、FFmpeg，然后复跑。

```bash
r5=$(mktemp -d)
python3 -m venv "$r5/venv"
py="$r5/venv/bin/python"
"$py" -m pip install -r cfsd/repro/requirements-cpu.txt -r cfsd/repro/requirements-browser.txt
OPENBLAS_NUM_THREADS=1 "$py" -B -m cfsd.repro.offline prepare --profile original --root "$r5/original"
"$py" -B -m cfsd.repro.reference_video --package "$r5/original" --out "$r5/reference"
```

连续真实输入仍在核对数据来源、许可和时间。各组可以先用本包验证纯 DIY 离线、显示器和录屏环境。

## 真实室内观测交接

从 A 目录运行 `python -B -m cfsd.repro.lounge --out "$(mktemp -d)/lounge"`。只按 HTTP Range 读取 Open3D 发布的 ZIP 目录、位姿和选定的 61 对导航观测及 3 对时间留出。范围覆盖第 1–301 帧的连续真实手持室内扫描，按原作者记载 30 Hz 对应名义 10.0 秒。下载 ZIP 没有单帧硬件曝光时间，因此将索引推算时钟标为名义时间。原始点云不进入输入。

`observed/SHA256SUMS` 的 SHA-256 为 `134b90d758dd2e259148b7256b87d1b73eccfc31968e16449845f7204f00a56b`。`evaluation/SHA256SUMS` 为 `607b3d2daa68d9ab54e175c3462ec3f79226794c919b5359886a50377e8805b5`，仅交评测。映射输入含 ASUS Xtion Pro Live 注册毫米光轴深度、原作者默认 K 与估计相机到世界轨迹。Git 交命令和哈希。 [生成回执](evidence/lounge-source.json) · [数据与使用条款](https://qianyi.info/scenedata.html)

## 固定延时计时与模型输入

已完成同一路线的 0 / 2,000 ms 计时，双档各 300 批。实测发送到接收中位数为 0.305 / 2,002.900 ms。两个模型的无权重 CPU 入口已读回。机器人实录可以按 B 命令独立生成，D 已读完 198 批，A 继续核对浏览器离线首中末及独立录屏。 [0 ms 原始回执](evidence/delay-pair-zero/demo.json) · [2,000 ms 原始回执](evidence/delay-pair-high/demo.json) · [实录与延时复跑](RUN.md) · [模型接口](MODELS.md)
