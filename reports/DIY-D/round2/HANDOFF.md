# D 第二轮先行包

首批四个截止快照使用 B 首轮正式发布的 multi-rig。输入版本 53a8dea4ff63d9538ea22c1a03e803792a5731b9，来自 reports/DIY-B/diy-b-sample.zip。本目录的 first/build/index.json、first/web/index.json 和 trajectory.json 可直接使用。第 0、2 帧只有左侧相机，前视为 null。原片保留输入字节，路径与可用性在每个 source.json 的 originals 中。米制 PLY 在 build，SPZ 在 web。C 可直接以 load_frame 读取 build/s*/views/side/frame.json，整数中心 K 已与 D 的半整数中心转换。

```bash
p=$(mktemp -d)
git fetch origin refs/heads/exec/diy-b-sensors
git show 53a8dea4ff63d9538ea22c1a03e803792a5731b9:reports/DIY-B/diy-b-sample.zip > "$p/b.zip"
unzip -q "$p/b.zip" -d "$p"
python -m cfsd.geometry build "$p/multi-rig/observations.json" "$p/build" --front-camera front-wide
python -m cfsd.geometry export "$p/build" "$p/web"
```
12f28c9716b6325eb216a2098dd0392e5dafe674bebcf61c732d0d62c71ca92f  b1.zip
3824f8df6c0edc996e5e739c779f7606882cab6494a7bac6270d6f0bed1c5ca3  multi-rig/observations.json
