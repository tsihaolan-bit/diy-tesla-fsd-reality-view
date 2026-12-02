# 首份纯 DIY 道路留出回归

从本提交根目录运行 `bash cfsd/enhance/round5_first.sh "$(mktemp -d)/av2"`。需 Python、NumPy、Pillow、curl、git，脚本在私有目录安装 pyarrow 20.0.0。已有相同版本时可用 C5_ARROW 指向安装目录。检查输出 preview/metrics.json 与本次交付，五个原始文件指纹在 raw_hashes 内。

[两扫对照 GIF](first/road.gif) · [留出指标](first/metrics.json)

D 投影实现固定 2efeabbad02b3212e1bec7cf2fb1a2e7a8d34ade。两次 Pittsburgh 实车 LiDAR 曝光相隔 100.196 ms，使用各扫实测位姿，先将首扫投到次扫相机，再以独立次扫评测。全图 3,174,400 像素，共同观测 72 个。此项用于下游检查稀疏深度与未知掩码。连续 RGB 序列另行验收。

强度预览由 © Argo AI, LLC 的 Argoverse 2 Sensor 数据生成，以 CC BY-NC-SA 4.0 提供。改动包括配准、投影、强度映射、显示池化和文字标注。显示时间为慢放。未包含原始扫描。[数据](https://github.com/argoverse/av2-api/tree/b7321d1f71f6ce0ecdd151f4f2b648338c191edd/tests/unit/test_data/sensor/test/7fab2350-7eaf-3b7e-a39d-6937a4c1bede) · [许可](https://creativecommons.org/licenses/by-nc-sa/4.0/)

## 连续手持 RGB-D 实录

运行 `bash cfsd/enhance/round5_diy.sh "$(mktemp -d)/c5"`，依赖 Python、NumPy、SciPy、Pillow。左为建图曝光，中为它在稍后目标位姿的 D 最近深度投影，右为独立留出曝光。共 49 对，留出窗口 12.804 秒，RGB 时间索引步长 8、同一 Kinect 的目标晚 3 次采集。脚本还复跑 B 的合成前／前加侧对照。每个目标有原生像素坐标的限采样损失掩码。

[连续手持实录预览](handheld/replay.gif) · [逐曝光质量](handheld/quality.json) · [199 个输入文件指纹](handheld/sources.json)

原始数据为 J. Sturm, N. Engelhard, F. Endres, W. Burgard, D. Cremers 的 TUM RGB-D Benchmark，Freiburg 1 XYZ，CC BY 3.0。此处派生 GIF 经过抽帧、校正、下采样、投影和拼接，以同一许可提供。传感器为室内手持 Kinect，位姿来自光学动捕。使用公开镜像的固定提交逐文件取样。[原始论文与许可](https://cvg.cit.tum.de/_media/spezial/bib/sturm12iros.pdf) · [数据说明](https://webshare.cvg.cit.tum.de/g/rgbd/dataset/) · [镜像](https://github.com/xixu-me/rgbd-slam/tree/3acc1508e3c8a70274b569a9caf98910ce10ca77/dataset/rgbd_dataset_freiburg1_xyz) · [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)

## B 的实录与 D 的条件包

从 C 根目录运行以下命令。第一条生成约 30 秒 AZIMUT-3 室内移动机器人回放，后两条只在私有 CPU 上验证官方读取。项目 fork 的 StreetNVS 和 TRI-ML 的 AnyView 由脚本分别锁定。B 实录媒体的单独再分发许可未注明，回放和条件视频在使用者本地生成。

```bash
w=$(mktemp -d)
bash cfsd/enhance/round5_robot.sh "$w/diy"
bash cfsd/enhance/round5_models.sh street "$w/street" "$w/diy/robot" "$w/diy/robot-quality/diy.gif"
bash cfsd/enhance/round5_models.sh anyview "$w/any" "$w/diy/robot" "$w/diy/robot-quality/diy.gif"
```

D 的 f231fb4182815c5bf82f84d8bf52e11e599b11ab 合成条件包在官方读取器通过数据形状检查；逐像素语义检查发现全部 125,440 个掩码值反向。StreetNVS 规定黑色为已观测，白色为未知。C 的 street 命令保留原始 ZIP，验证 metric.npz 的米制深度与支持，再生成独立 checked-condition 目录。该副本重进同一官方入口，错位值为 0。[原包与修正指纹](evidence/d-mask.json) · [上游掩码定义](https://github.com/tsihaolan-bit/StreetNVS/blob/fd002eafa62589bd84d44f87e4fc8461fcec3354/data_processing/README.md#output-format)

D 在 8a720be23684997f6cf087aa1aaebbc764b67f99 修复了生成端。新固定包已经通过 C 的合成和实录直接回读，最终整段命令和道路补测见 [RESULT.md](RESULT.md)。
