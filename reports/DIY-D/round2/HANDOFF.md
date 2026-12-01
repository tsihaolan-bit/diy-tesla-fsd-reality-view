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

## 第二轮 B 共同记录

真实 B 发布提交 `23bee7a80ff6e35a035eb8e0d43dc34d2b79660e`，seed 42002。short 的 SHA256SUMS 哈希为 `f1296f5d5c302b0a68b8bc3d146de9f52828d12a476970de5a1ac919a3019da9`。直接读取 common-short/build/index.json 与 common-short/web/index.json；截止时间和原片清单在逐快照 source.json。输入 30 个采样槽，23 个双相机同步组，另外 7 个只有左相机。下列命令从 B 已发布的 Rig 重建。

```bash
python -m cfsd.geometry build "$work/short-rig/observations.json" "$work/short-build" --front-camera front --require-sync --key-every 15 --voxel .12 --conservative
python -m cfsd.geometry export "$work/short-build" "$work/short-web"
python -m cfsd.geometry replay "$work/short-web" --at-ns 1800000012007000123
```

## 全段与正式同步索引

B `042d50156d5b685d25966286765bb8a2873ae8ba` 正式使用 build-recording，在 observations.json 中给出 sync_index_path。D 自动读取该文件并在 trajectory.json 的 sync 中登记原文件 SHA；普通旧 rig 仍可显式选择 --sync-rig 运行原版同步器。负例使用 B 的 --mode diagnostic 和 D 的 --sync-rig，严格路径使用 B 的 --mode multi-required 和 D 的 --require-sync。

common-full/web 是自包含回放包，raw/ 含 593 路次原片，trajectory.json 覆盖全部 300 个时刻。C/E/F 可继续使用 D `82a03ae22b8dcaff94b27e5fd80be695339f0a5c` 发布的 6 个几何快照；从 B 正式同步索引回放得到的逐快照资产与该版字节一致。完整命令、运行成本与误差见 [RESULT.md](RESULT.md)。
