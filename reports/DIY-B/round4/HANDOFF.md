# DIY-P0-B-004 首批交付

在仓库根目录运行。目标目录须尚未存在。CPU 上可直接下载校验过的 3.6 MiB 官方压缩包，也可传 `--archive /path/SampleRedwoodRGBDImages.zip` 使用已有副本。

```bash
python -B -m cfsd.sensors.public_capture redwood --output /tmp/b004-redwood
```

- **B → D → E → A** 使用 `/tmp/b004-redwood/rig/observations.json` 和其同目录资产。包含登记到 RGB 像素网格的 0–3 帧、毫米深度和各帧 c2w。D 可从 0.025 m 体素起跑。源采集时间未知，输入时间是人工安排的 10 Hz 演示时钟。
- **B → C** 单独使用 `/tmp/b004-redwood/evaluation/reference.json` 和该目录内的第 4 帧 RGB、深度、内参与位姿。它既不在建图输入中，也不作为 D 的视角请求。
- SHA-256 分别为原始压缩包 `4f161ba04d81cbe628fc69dac20552749f1b255b0090fe51c766e5d02355937b`，观测清单 `dc241839cbe7eb2892e461e5e02aed75cd1b27fe5baeca21e1b4507c63848952`，Rig 观测清单 `1c8e4a981cabbafcb71bae3c3fc8b11e9d04ccfaeb32c7600a82a79d8f756f86`，留出清单 `60f7190ae929934758e66e2b36fde2ef9775474cc5f97625ec7a8b3a4948b507`。逐资产哈希与原始里程计文本位于各自数据目录。
- 数据来自室内 living-room1 RGB-D 片段，随包提供 PrimeSense 内参，具体设备型号未知。位姿来自 `odometry.log` 的 camera-to-world，单位米。媒体许可待核实，本交付发布复跑工具、来源与哈希。 [Open3D 样例说明](https://www.open3d.org/docs/latest/python_api/open3d.data.SampleRedwoodRGBDImages.html) [官方压缩包](https://github.com/isl-org/open3d_downloads/releases/download/20220301-data/SampleRedwoodRGBDImages.zip)
