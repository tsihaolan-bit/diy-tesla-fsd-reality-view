# D 首块（第二轮程序合成路线）

A/E/F 可直接读 [web/index.json](first/web/index.json)、[时间事件](first/events.jsonl) 和 [米制几何索引](first/build/index.json)。事件 first_chunk_ready 在实际 SPZ 解码、原片检查和索引发布后发出；消费 JSONL 每行一条。首块 front-0000 为 1,690 点，SPZ SHA-256 为 661bee10cd9c821f256fa8fe09f4b2637a5ff50a729c7e1fede3534a8254a608。

在本提交仓库根目录执行（Python、NumPy、Pillow），使用全新输出目录。小输入仅含一帧已注册的前视 RGB-D 与其标定、位姿、虚拟视点。父记录 SHA256SUMS 为 1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad，规范化由 B 042d50156d5b685d25966286765bb8a2873ae8ba 完成。首发时间来自完整 293 次前视曝光索引的第一帧。独立摘取第一帧复跑所得 web 目录逐字节相同。

```bash
run=$(mktemp -d)
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
python -m cfsd.geometry.stream reports/DIY-D/round3/first-input/observations.json "$run/first" --first-only
diff -qr reports/DIY-D/round3/first/web "$run/first/web"
```
