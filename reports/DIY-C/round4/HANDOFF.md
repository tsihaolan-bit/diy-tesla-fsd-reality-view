# Agent C 第四轮首包

[评分 JSON](indoor.json)对应室内样例 00004。建图只用原片、注册深度和里程计 00000–00003。以下从 C 仓库根目录复跑，媒体生成在私有临时目录。

```bash
w=$(mktemp -d)
d=3cc552e3704b8209f95459f231e680561ff50c42
git fetch --no-tags origin "$d"
mkdir "$w/D"
git archive "$d" cfsd/geometry rv | tar -x -C "$w/D"
curl -fLsS https://github.com/isl-org/open3d_downloads/releases/download/20220301-data/SampleRedwoodRGBDImages.zip -o "$w/redwood.zip"
OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$w/D" python -m cfsd.enhance.redwood_four "$w/redwood.zip" "$w/review"
cmp "$w/review/score.json" reports/DIY-C/round4/indoor.json
```

E 可从该目录直接读 mapping-00003.png、reference.png、geometry.png、support.png、unknown.png 和遮挡／前景冲突掩码。白色表示该属性成立。独立参考为 00004 号真实观测；投影的基本几何关闭增强。ZIP 按 SHA-256 校验，仅按白名单读取指定成员。数据与媒体留在本机。
