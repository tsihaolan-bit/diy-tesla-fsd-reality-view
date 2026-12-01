# E / A 可立即复跑的 C 包

首包 handoff/index.json 取自 D 已发布提交 f7abdefdb0f62c83252b9c1f98ac3263e2da1582 的 reports/DIY-D/build 第一个快照。包含 follow、side、bev 三个固定视角。按快照、view_type 查找 view，再读取 geometry、enhanced_rgb 和两种 pixel_masks；同一索引项的 difference 为逐通道绝对差，confirmed_at_snapshot 是 D 在该截点的几何确认掩码。输出均标为 mock。D 原图、深度和支持掩码逐文件哈希一致。

在 C 分支根目录运行。D_ROOT 指向 D 固定检出的 reports/DIY-D；E_ROOT、B_ROOT 分别指向 E 的 e3e72fd1588686847143d99f2f678becc3eddbb4 和 B 的 53a8dea4ff63d9538ea22c1a03e803792a5731b9。PYTHONPATH 使用只读检出，不需合并分支。

```bash
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
export PYTHONPATH="$E_ROOT:$B_ROOT"
work=$(mktemp -d)
python -m cfsd.enhance.d_export "$D_ROOT/build" "$work/pkg" --mode mock
python -m cfsd.sensors validate-c-view --view "$work/pkg/s00000/follow/view.json"
python -m cfsd.enhance.e_library "$D_ROOT" "$work/pkg" "$work/e" --view follow
python -m cfsd.viewer.serve --library "$work/e/library.json" --deps "$E_NODE_MODULES" --port 8775
```

E 观察台中勾选「显示 AI」后选择修复或补全，各自只显示对应类别的改动。相机支持掩码白色为有观测，修复/补全白色仅表示该类像素发生改变。关闭、延迟路径分别用 --mode off 和 --mode timeout，输出到新的目录。当前首包固定 D 上轮的合成发布物，整段共同记录单独记账。

第二批为 common-full/index.json，直接消费 D 发布提交 82a03ae22b8dcaff94b27e5fd80be695339f0a5c 的 reports/DIY-D/round2/common-full。B full 的 SHA256SUMS 哈希为 1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad。D 保留 6 个关键快照，C 为每个快照导出 3 个视角，几何及可用确认掩码原字节保留。共同记录的运动状态未判定，C 只对当次确认且有几何支持的像素做无邻域、无历史的 mock 色调修复；补全掩码为空。完整记录中的原片缺失时刻见 D 的 trajectory.json。E 可将 D_ROOT 改指上述 common-full，C 包改为本报告旁的 common-full，E_ROOT 取 1002e349ba8542d72f91c9d871a3137b6720bd84，沿用 e_library 命令；serve 增加 --offline。
