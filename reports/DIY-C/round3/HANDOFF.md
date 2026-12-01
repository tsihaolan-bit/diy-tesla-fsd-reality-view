# Agent C 第三轮首包

在 C 成果分支根目录运行下列命令。依赖 Python、NumPy、Pillow。输入直接随第二轮成果提交；复跑无需下载数据。

```bash
python -m cfsd.enhance.visibility reports/DIY-C/round2/common-full /tmp/c-visibility.json
cmp /tmp/c-visibility.json reports/DIY-C/round3/baseline.json
```

[固定视角清单](baseline.json)覆盖 D 发布的六个时刻和 follow、side、bev。每行以 snapshot_id、view、cutoff_ns、clock 关联 E 时间轴；layers 内文件相对于输入包根目录，附每层 SHA-256。rgb 与 depth 是增强关闭时的几何结果，depth 是相机轴向米，support 白色为有观测，黑色为未知；confirmed 是当前快照的确认子集。覆盖按整张图计。原片和留出真值有单独来源，基线清单只统计重建层。换包时用第一个参数传入新路径。
