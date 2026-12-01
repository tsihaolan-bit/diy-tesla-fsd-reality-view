# Agent C 第三轮首包

在 C 成果分支根目录运行下列命令。依赖 Python、NumPy、Pillow。输入直接随第二轮成果提交；复跑无需下载数据。

```bash
python -m cfsd.enhance.visibility reports/DIY-C/round2/common-full /tmp/c-visibility.json
cmp /tmp/c-visibility.json reports/DIY-C/round3/baseline.json
```

[固定视角清单](baseline.json)覆盖 D 发布的六个时刻和 follow、side、bev。每行以 snapshot_id、view、cutoff_ns、clock 关联 E 时间轴；layers 内文件相对于输入包根目录，附每层 SHA-256。rgb 与 depth 是增强关闭时的几何结果，depth 是相机轴向米，support 白色为有观测，黑色为未知；confirmed 是当前快照的确认子集。覆盖按整张图计。原片和留出真值有单独来源，基线清单只统计重建层。换包时用第一个参数传入新路径。

## 留出层与 E 对接

[比较索引](comparison/index.json)的每行按同一 snapshot_id、cutoff_ns、clock、view 联接。坐标从左上角起，整数 (x,y) 是像素中心。layers 路径基于第二轮 common-full；originals 路径基于 D build/<d_snapshot>，available=false 表示该相机在本次缺帧。reference 路径基于 [eval-only](eval-only/index.json)，evaluation_layers 路径基于 comparison，白色表示该项成立。边界、空域误报、未知、严格策略所放弃像素和再次显露区都是评测侧 PNG。可用 [E 资产哈希](review/e-catalog.json)逐层核对。同源照片保持机位身份。请在 E 以评测来源显示留出 RGB、真值和叠层，保留原始固定投影；自由视角不复用固定栅格指标。

完整独立复跑使用 `bash cfsd/enhance/round3_replay.sh /tmp/diy-c3-new`，末参数为新建的私有目录。脚本只读取固定的 B/D/E 提交。已有新包时可只运行下列两步，输入路径和 schema 见 [RESULT.md](RESULT.md)。

```bash
python -m cfsd.enhance.d_export "$D_BUILD" "$NEW_C"
python -m cfsd.enhance.heldout "$NEW_C" "$D_BUILD" "$B_MAPPING" "$EVAL_ONLY" "$NEW_COMPARISON"
```
