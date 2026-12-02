# D 首批可运行演示

[动态预览](first/preview.gif) · [首中末图](first/first-middle-last.png) · [每个快照的观测截止、原片和 SPZ 哈希](first/frames.json)

本批使用固定第四轮程序合成路线，30 秒传感器时间、7 个真实导出的几何快照。图左是对应相机观测，图右按请求位姿对 DIY 体素点做最近深度投影；暗区缺少投影点。GIF 每块展示 650 ms，原始时间见逐帧标签。没有模型输出。

从成果检出根目录运行，Python 需要 NumPy、Pillow。上轮产物提交 49e3e865990d17ca057ccd5c7923146bf4f9a1a3，ZIP SHA-256 为 d05044f3984acd4afc4ecd36c07bd07df8466ac0c1a681eafd865cecd63b3f2d。

```bash
w=$(mktemp -d)
unzip -q reports/DIY-D/round4/live-dual-30.zip -d "$w/scene"
PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 python -m cfsd.geometry.demo "$w/scene" "$w/demo"
cmp "$w/demo/frames.json" reports/DIY-D/round5/first/frames.json
```
