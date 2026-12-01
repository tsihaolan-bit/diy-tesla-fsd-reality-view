# DIY-P0-D-001 · 有限观测几何建图与场景导出

两个历史传感器批次各自产出一个可独立回放的米制三维快照，包含静态点、当时的移动体及三视角的 RGB、深度和观测掩码。CPU 实测已走通原版 SPZ 导出和解码、PLY 读回、旧 B 样例的标定与投影对齐；末帧导出 9,824 个静态点和 509 个动态点。侧向新视角仍有显著遮挡误差，末帧深度绝对误差 P95 为 1.7201410591074693 m，本轮 B 的正式样例、F 独立读回、实车和 GPU 尚待验证。

![两次观测及重建三视角](sample.png)

左右依次为源相机、跟随、侧向、俯视。第一、二排分别对应前后两次观测。末排左图是源相机观测的移动体掩码，右三图是末次快照的支持掩码，白色表示有几何支持。黑色未知区保留；移动体之外的遮挡面仍可能被错误背景点覆盖。

## 任务与版本

| 事件 | 记录 |
|---|---|
| 发布 | MAINLINE 的 taskD / `2bcadff231f926f9115e174669411c3bf2deee85`，DIY-P0-D-001 v1.0 |
| 领取 | 2026-12-01（UTC+8），Agent D 在本聊天回报身份、版本、基线与成果分支 |
| 开工 | 独立 checkout，基线 `f85a15bfb09632c1699358f60fde584cc8795bbe`，分支 `exec/diy-d-geometry` |
| 交付 | 本报告，附输入、原版可读包、逐快照 Web SPZ、米制 PLY、测量和测试记录 |
| 通过审核 | 未做，由 MAINLINE 对实际收到的 SHA 验收 |

提交依次为 `c1af536ad5183c8eecf0aa480d2089becb5f4307`（实现、样例与原始测量），`5fbe22d413490e1417c347ca19b1ad9aaae6fef8`（移动体单位回归与冻结环境）以及 `DIY-D: 交付验收报告与完整变更清单`（本报告提交，其完整 SHA 用下方 Git 命令读取并在聊天交付时回报）。全部变更逐文件列于 [FILES.txt](FILES.txt)。范围只有 cfsd/geometry 和 reports/DIY-D。

## 验收

| 任务要求 | 状态 | 本机证据 |
|---|---|---|
| 两帧有限观测、遮挡体、移动体，移除目标真值后仍可重建 | PASS | [固定源输入](input/observations.json)；测试删去独立答案目录后逐文件比对首快照 |
| 原版 rig、坐标、毫米/米及非单位外参 | PASS | 未修改的 load_rig 读取双帧，米/毫米对两帧的动态 XYZ/RGB、静态 PLY、侧向深度逐值一致；LiDAR 经非单位刚体外参投回每 7 像素采样位置。[测试](../../cfsd/geometry/tests/test_geometry.py) |
| 旧 B 的同份样例与已知点 B/D 落点 | PASS | B 的固定代码生成并自行校验 manifest；D 的正常 build 消费未改动的 manifest，再对比 B 和 D 的源点、颜色及目标像素。[旧 B 实验](old-b.json) |
| 本轮 B 已版本化 rig/sidecar 实物 | 未做 | 截至交付检查，远端查询 `refs/heads/exec/diy-b-sensors` 无结果。D 自建输入的原版 rig 结构已验证，侧车字段是 D 的临时约定。 |
| 未来观测隔离、纳秒钟域与相对秒 | PASS | 替换第二帧深度后，首快照每个文件仍逐字节相同，第二快照 PLY 改变。未来资源不存在也能构建早期快照。[测试日志](tests.txt) |
| 近远遮挡、动态残影、未知保留 | PASS | 同像素近点胜出；两个时刻移动体的 Y 范围互不相交，静态图中未发现移动体的特征颜色。原点数、极值和各视角误差见 [测量](measurements.json) |
| 导出原版 bundle、静态及动态 SPZ、米制 PLY | PASS | [建图索引](build/index.json)、[回放索引](web/index.json)、[原版 exporter 输出](export.txt)。原版 decode_spz 验证全部四个 SPZ，独立解析两份 PLY，与输入 NPZ 逐点核对 |
| 三视角 RGB/深度/支持/动态/确认掩码，侧向长尾复查 | PASS | [末帧三视角及来源](build/s00001/source.json)；深度误差和掩码均以独立目标射线验收 |
| F 独立读回、C/E 联调、实车、训练高斯与 GPU | 未做 | 已交付可直接读取的文件；本轮 D 的原版解码验证为本机实测 |
| 冻结哈希、环境与路径审计 | PASS | [环境记录](environment.json)、[逐文件清单](FILES.txt)。原项目冻结检查输出 `OK: 251 listed files checked, 0 problems` |

## 本机实测

自建输入两批采集时刻分别为 `1796100000000000123` 和 `1796100000125000130` ns，属于 fixture_capture_ns 域。源图 128×80，目标视角 96×64。前景遮挡箱保持静止，另一箱体沿 +Y 移动；动态掩码来自合成源相机标注。原版 Web 时间线把第二帧相对秒舍入成 0.125，source.json 的纳秒字符串保留末尾 7 ns。每次重建以截止前的源帧融合；导出与回放只读冻结 bundle。每个时刻使用独立的静态图与当时的动态点，存储成本随历史增加。[第二个快照](build/s00001/source.json)

| 快照 | 视角 | 有支持像素 / 总数 | 与真值有配对的像素 | 绝对深度误差 P95（m） | 误差 > 10 cm 的配对像素 |
|---|---|---:|---:|---:|---:|
| 首帧 | 跟随 | 2209 / 6144 | 2138 | 0.1327880570703571 | 194 |
| 首帧 | 侧向 | 1942 / 6144 | 1927 | 2.6469566310940293 | 721 |
| 首帧 | 俯瞰 | 1268 / 6144 | 1260 | 0.44822078531438203 | 91 |
| 末帧 | 跟随 | 2380 / 6144 | 2302 | 0.15152284571684285 | 262 |
| 末帧 | 侧向 | 2464 / 6144 | 2448 | 1.7201410591074693 | 700 |
| 末帧 | 俯瞰 | 1895 / 6144 | 1883 | 0.789591598510742 | 149 |

覆盖率的分母为全部目标像素。末帧侧向另有 16 个有投影而目标真值无表面的像素。末帧 BEV 有 31 个像素显示为动态，其中 14 个落在真值动态轮廓外。**推断**为采样稀疏、像素离散化与前后表面遮挡共同影响，未做逐像素归因。[原始测量](measurements.json)

| 原版 SPZ 解码 | 首帧 | 末帧 |
|---|---:|---:|
| 静态点数 | 5860 | 9824 |
| 动态点数 | 277 | 509 |
| 静态轴向最大坐标偏差（m） | 0.0009764432907104492 | 0.0009764432907104492 |
| 动态轴向最大坐标偏差（m） | 0.0009725689888000488 | 0.0009741783142089844 |
| 静态 / 动态最大 RGB 通道误差（0–255） | 1 / 1 | 1 / 1 |
| 解码各向同性 sigma（m） | 0.022092876955866814 | 0.022092876955866814 |

初始化 sigma 为 0.0225 m。验证程序按原版 Morton 顺序逐点检查 XYZ、RGB、sigma 与不透明度；两帧 PLY 的 float32 XYZ、uint8 RGB 与各自 static.npz 精确一致。末帧解码几何包围盒为 (2.908203125, −3.9921875, 0.0) 到 (8.8046875, 4.0, 3.294921875) m；原版 Web timeline 的 bounds 定义为 1%/99% 分位数。F 可分别复读 [静态 SPZ](web/s00001/static.spz)、[动态 SPZ](web/s00001/objects/f00000.spz) 和 [米制 PLY](build/s00001/static.ply)。[核验代码](../../cfsd/geometry/verify.py)

旧 B 的原版样例包含 LiDAR-only 几何的首帧和 RGB-D + LiDAR 的第二帧，均带 RGB，LiDAR 的真实 ID 为 synthetic_lidar。D 根据 B 的光学世界定义同时旋转世界、相机和 LiDAR；外参从原始文件读取。统一这样换轴后，两帧分别有 1749 和 248017 个源点与 B 对齐，目标中 1749 和 235586 个落点的索引、行、列逐值一致。已知半像素样例使用同一份 3D 点输入两个实现，返回的像素集合为 (239,416)、(240,415)，坐标顺序为行、列。[逐帧证据](old-b.json)

## 复现与交接

在当前成果提交的仓库根目录执行。三类来源按每个 snapshot 的 source.json 标注。生成器只将历史传感器文件交给 build，目标真值单独供 verify 使用。前置依赖版本见 [环境记录](environment.json)；格式与时空字段见 [README](../../cfsd/geometry/README.md)。

```bash
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
work=$(mktemp -d)
python -m cfsd.geometry.fixture "$work/observed" --truth "$work/oracle"
python -m cfsd.geometry build "$work/observed/observations.json" "$work/build"
python -m cfsd.geometry export "$work/build" "$work/web"
python -m cfsd.geometry.verify "$work/build" "$work/web" "$work/oracle" "$work/measurements.json"
diff -u reports/DIY-D/measurements.json "$work/measurements.json"
python -m unittest discover -s cfsd/geometry/tests -v

# 使用 B 固定版本，检出及生成物均放私有临时目录。
git clone --filter=blob:none --no-checkout --single-branch --branch exec/nvs-b-sensors https://github.com/tsihaolan-bit/Challenger_localVLM.git "$work/b"
git -C "$work/b" archive bc3be80510dbdc7de5f8258ca005e6766d3e54e9 nvs/sensors | tar -x -C "$work/b"
export PYTHONPATH="$work/b"
python -m nvs.sensors fixture --output "$work/b-input"
b_manifest="$work/b-input/observed/scene_manifest.json"
python -m nvs.sensors validate-scene --manifest "$b_manifest"
python -m cfsd.geometry build "$b_manifest" "$work/b-build"
python -m cfsd.geometry export "$work/b-build" "$work/b-web"
python -m cfsd.geometry.tests.compare_old_b "$b_manifest" "$work/b-build" "$work/b.json"
diff -u reports/DIY-D/old-b.json "$work/b.json"

# 核对全部提交、最终 SHA、范围及原版核心。
base_sha=f85a15bfb09632c1699358f60fde584cc8795bbe
git log --reverse --format='%H %s' "$base_sha"..HEAD
git rev-parse HEAD
git diff --name-status "$base_sha"..HEAD | diff -u reports/DIY-D/FILES.txt -
git diff --exit-code "$base_sha"..HEAD -- rv tools tests viewer LICENSE LICENSES.md NOTICE
git rev-list --merges "$base_sha"..HEAD
git ls-remote origin refs/heads/exec/diy-d-geometry
```

## 来源、已知偏差与阻塞

- 原版 DIY 使用固定基线的 rv.geom、未修改的 tools/export_web3d.py 和 decode_spz；NumPy 体素融合按 rv.memory.PointMemory.fuse_insert 的每帧一票及累计权重封顶规则实现。原始 [Apache-2.0 LICENSE](../../LICENSE)、[NOTICE](../../NOTICE)、[上游各项资产许可](../../LICENSES.md) 保留。自建示例及显示图由本次解析几何生成，未打包 GLB、第三方场景或权重。
- 本机使用原有 Python 3.12.14、NumPy 2.3.5（BSD-3-Clause）、Pillow 13.0.0（MIT-CMU）；旧 B 复验额外用预装 jsonschema（MIT）。旧 B 取上述固定提交的工具原地运行，没有再分发该仓源码或样例。格式化工具 Ruff 0.11.13（MIT）仅安装到私有 `/tmp/diy-d-format-tools`，uv 缓存仅在 `/tmp/diy-d-format-cache`，无共享安装。冻结哈希、原版关键文件 Git 对象哈希及旧 checkout HEAD 均有记录。[环境记录](environment.json)
- **引用的历史实测**：旧 D 自建静态场景侧视深度 P95 为 2.8343837178553346 m。本轮使用不同场景、内外参、分辨率和动态物体，两组数字不构成改进率。[旧 D 固定报告](https://github.com/tsihaolan-bit/Challenger_localVLM/blob/8cdcacfd565d48ca2f9e48249c805174a64095dc/reports/NVS-D/RESULT.md)
- **跨组阻塞**：`git ls-remote --exit-code origin refs/heads/exec/diy-b-sensors` 返回退出码 2，stdout 和 stderr 均为空。旧 B 固定样例真实执行与本轮 D 临时 rig/侧车验收已分别完成。本轮正式 B 样例仍待发布，对接字段可能有差异。
- **已知限制**：缺动态标注的输入按静态处理。跨曝光外参漂移、真实传感器分割误差、重叠时间批次和全动态首帧未获得有效场景验收；后两种情况会显式报错。static.spz 是点云初始化，未训练高斯。历史几何支持和当前批次深度一致性由两种掩码分别表达；高危现场判定仍须车端感知。
