# DIY-P0-B-004 首批交付

在仓库根目录运行。目标目录须尚未存在。CPU 上可直接下载校验过的 3.6 MiB 官方压缩包，也可传 `--archive /path/SampleRedwoodRGBDImages.zip` 使用已有副本。

```bash
python -B -m cfsd.sensors.public_capture redwood --output /tmp/b004-redwood
```

- **B → D → E → A** 使用 `/tmp/b004-redwood/rig/observations.json` 和其同目录资产。包含登记到 RGB 像素网格的 0–3 帧、毫米深度和各帧 c2w。D 可从 0.025 m 体素起跑。源采集时间未知，输入时间是人工安排的 10 Hz 演示时钟。
- **B → C** 单独使用 `/tmp/b004-redwood/evaluation/reference.json` 和该目录内的第 4 帧 RGB、深度、内参与位姿。它既不在建图输入中，也不作为 D 的视角请求。
- SHA-256 分别为原始压缩包 `4f161ba04d81cbe628fc69dac20552749f1b255b0090fe51c766e5d02355937b`，观测清单 `b322fb913d1df545d1ce80cf4002eabcaaadb30cb44960cfb0f5a90e3223baf6`，Rig 观测清单 `57f31465b8c713f7880d7a9e979d62ebc89f9347ead7a71ed3c1616c13247831`，留出清单 `61ff2cb68e319b87a0368fd74704ed3fa9ecb451191e9c48faa4d05ac29c1428`。逐资产哈希与原始里程计文本位于各自数据目录。
- 数据来自 Augmented ICL-NUIM living-room1 的合成室内 RGB-D 片段，随包提供 PrimeSense 模型内参。位姿来自 `odometry.log` 的 camera-to-world，单位米。媒体许可待核实，本交付发布复跑工具、来源与哈希。 [Open3D 源码](https://github.com/isl-org/Open3D/blob/v0.19.0/cpp/open3d/data/Dataset.h#L1039-L1043) [原数据说明](https://www.redwood-data.org/indoor/dataset.html) [Open3D 样例说明](https://www.open3d.org/docs/latest/python_api/open3d.data.SampleRedwoodRGBDImages.html) [官方压缩包](https://github.com/isl-org/open3d_downloads/releases/download/20220301-data/SampleRedwoodRGBDImages.zip)

## 按时投递合成输入

```bash
w=$(mktemp -d)
python -B -m cfsd.sensors.round4_capture --resolution 64x40 --layout front-side --profile full \
  --output "$w/source" --evaluation "$w/holdout"
python -B -m cfsd.sensors.timed_replay --input "$w/source" --output "$w/feed"
```

将 `feed/` 暴露给 D，用 `receipts.jsonl` 发现到达的 chunk。chunk 中的 `packet.json` 使用 `diy-d-batch/1`，含 RGB、毫米深度、每资产 SHA-256 和完整坐标链。同一逻辑包的重复投递仍保持同一个 D 序号和包内容，接收顺序另有独立计数。留出清单 `holdout/reference.json` 仅供 C。64×40 双映射相机的 30 秒样例观测索引 SHA-256 为 `51cda24d6318fbd17dbc1557b3dd63450fd48525e03ede4312f2504306d71034`，独立评测索引 SHA-256 为 `bf173d10edb125d851e9d0a799b7f8acb02679472d04b1c197dcef957a1c58d6`。
