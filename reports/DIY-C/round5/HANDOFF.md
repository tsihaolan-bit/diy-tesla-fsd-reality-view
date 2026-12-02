# 首份纯 DIY 道路留出回归

从本提交根目录运行 `bash cfsd/enhance/round5_first.sh "$(mktemp -d)/av2"`。需 Python、NumPy、Pillow、curl、git，脚本在私有目录安装 pyarrow 20.0.0。已有相同版本时可用 C5_ARROW 指向安装目录。检查输出 preview/metrics.json 与本次交付，五个原始文件指纹在 raw_hashes 内。

[两扫对照 GIF](first/road.gif) · [留出指标](first/metrics.json)

D 投影实现固定 2efeabbad02b3212e1bec7cf2fb1a2e7a8d34ade。两次 Pittsburgh 实车 LiDAR 曝光相隔 100.196 ms，使用各扫实测位姿，先将首扫投到次扫相机，再以独立次扫评测。全图 3,174,400 像素，共同观测 72 个。此项用于下游检查稀疏深度与未知掩码。连续 RGB 序列另行验收。

强度预览由 © Argo AI, LLC 的 Argoverse 2 Sensor 数据生成，以 CC BY-NC-SA 4.0 提供。改动包括配准、投影、强度映射、显示池化和文字标注。显示时间为慢放。未包含原始扫描。[数据](https://github.com/argoverse/av2-api/tree/b7321d1f71f6ce0ecdd151f4f2b648338c191edd/tests/unit/test_data/sensor/test/7fab2350-7eaf-3b7e-a39d-6937a4c1bede) · [许可](https://creativecommons.org/licenses/by-nc-sa/4.0/)
