# KITTI 侧视重影 · E 给 D、C、G 的复验入口

KITTI 04 使用 D 的第五轮固定导出 `6713726fbb082ab544e92b2d177e1016c53b369d`。E 在云端用 Chromium / SwiftShader 读取彩色左相机、同步 Velodyne、P2 / Tr 与 odometry 04 参考位姿。前、中、末三份原片的帧号分别为 0、25、50。下表为独立新页面仅请求一份 SPZ 时的输入与实际 framebuffer PNG 指纹。首份证据使用车体相对侧视，Three 车头前、上、右坐标的 eye 为 [18,7,26]、target 为 [18,0,0]，绘制缓冲 384×216。每帧仅挂一个静态 mesh，动态 mesh 为零。G 的源片段、机位和 SPZ 尚待提供，当前是云端代理样例。

| 截止 ns | 点数 | SPZ SHA-256 | 单独加载侧视 PNG SHA-256 |
| ---: | ---: | --- | --- |
| 0 | 12910 | 69aeddb8a6e673d1b72e02d0cf8b0bab0fb2099af39469f055a26f634bf51405 | 802ac3e8ff14951df2c4228b39e8748de2d498e57a903b2291a4d636fb3d59ef |
| 2604383000 | 120000 | 7634d3f187259fdbd5afd118a40c4b92dd1eafa765aecebdef9b5d3ac92361b1 | d268a5e50ff2ba5c1a269b98ed33122ce5a5a8683618303175e0c85cb155b47e |
| 5207869000 | 120000 | 578b2ad001316aee04e72b3a7c48a673b44348cfc285da2924c6cf3c18e36a60 | ef5a3e6aadfef6a2699bf60ee973af569fe91442b05d56244d7fc122cc6dd42d |

## 复跑

按 D 固定命令生成 `$V/out/scene`，或直接使用上一轮缓存。A 的离线 Three / Spark 资源与本轮 HANDOFF 相同。以下命令从 E 仓库根目录运行，Node 使用 Playwright、系统 Chromium（可设 DIY_CHROMIUM）。[D 的 04 原料、许可与构建](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/6713726fbb082ab544e92b2d177e1016c53b369d/reports/DIY-D/round5/road/README.md) · [A 依赖及 0009 服务](HANDOFF.md)

```bash
python3 -B -m cfsd.viewer.serve --offline --port 18976 --a-package "$A_PACKAGE" \
  --live-export "$V/out/scene" --final-cutoff-ns 5207869000
# 在另一终端运行
node cfsd/viewer/tests/side_ghost.cjs --url http://127.0.0.1:18976 --out "$V/side-04"
curl -fsSL https://raw.githubusercontent.com/tsihaolan-bit/diy-tesla-fsd-reality-view/e94f0cc5f4fe2718c94c4ae5f7a692888ca40ee7/reports/DIY-C/round7/ghost-lock.json -o "$V/c-lock.json"
node cfsd/viewer/tests/side_ghost.cjs --url http://127.0.0.1:18976 --lock "$V/c-lock.json" --out "$V/side-c-lock"
```

`single-0/1/2.png` 是从新页面读取的三个 framebuffer。每个页面校验实际响应体的 SPZ 哈希。`switch-0/1/2.png` 来自依次发布三个真实截止后的同一个 iframe，`history-1.png`、`repeat-1.png`、`resume-2.png` 对应暂停后回看、重复选择和恢复实时。每张图都配有隐藏 Spark 后的 `-off.png`。原片、可见节点 UUID、Spark 显示映射、相机和投影矩阵、帧号、时间及 PNG 哈希保存在输出目录。C 的固定机位在世界 FLU 中为 eye [34,-70,15]、target [48,0,0.2]，画布 960×420。绑定的 SPZ 不符会报错。

## 提供给 D 的地图证据

在固定的 C 机位，新开的 04 中帧页面仅请求哈希 `7634d3f1…` 的地图。用当前及历史的前视彩色原片、已配准轴向深度和标定反投影，对比直接解码的该份 SPZ。历史车尾候选须距当前白色厢式车的表面超过 3 m，且后续截止中至少有一条原像素测量射线看到旧表面后方超过 1.25 m。以 22 cm 为查找半径，中帧有 207/207 个这样的历史测量位置仍能找到地图点，来自帧 0、6、12、18。当前车尾有 294/294 个测量位置能找到地图点。对应车道区域为 934/934，墙或栅栏混合框为 0/905，后者是原静态地图的覆盖缺口。该项计量的是表面支持，单个点没有车辆实例标签。首、中、末的完整分母与分子可独立复算。[中帧原片和单份地图](evidence/04-mid-isolated.jpg) · [面积和距离计数](evidence/04-controls-before.json) · [C 的固定区域及机位](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/e94f0cc5f4fe2718c94c4ae5f7a692888ca40ee7/reports/DIY-C/round7/ghost-lock.json)

```bash
python3 -B -m cfsd.viewer.tests.side_controls "$V/out/scene/web" "$V/out/scene/web" "$V/c-lock.json" "$V/controls-before.json"
```

报告中的 KITTI 图片为非商业验证用派生媒体，包含选帧、渲染、裁切、缩放和拼接。KITTI Vision Benchmark Suite — Andreas Geiger、Philip Lenz、Christoph Stiller、Raquel Urtasun 等，派生媒体沿用 CC BY-NC-SA 3.0。[KITTI](https://www.cvlibs.net/datasets/kitti/) · [许可](https://creativecommons.org/licenses/by-nc-sa/3.0/)

## D 修正后的 KITTI 04

D 分层版固定于 `e42156fbdf9e6289bc2487bb76687cdf4531e3c4`。E 用相同 105 个公开源文件和该提交的 `road_clip --split-lead-vehicle` 生成完整九快照，逐字节对照发布 ZIP 中三个时刻的全部 21 个场景文件，ZIP SHA-256 为 `44b13ff4466512e9bcc58a05573ca1d33d3cb7ca7d593638e44c5aead44a1bb2`。三帧相机位姿、原片与截止沿用旧图，新增当前车层只含该时刻实测点。Viewer 碰到动态地图时沿用已交付的逐 bundle 回退路径，每次提交同时激活静态背景与当前物体。回看及恢复会记录整个场景树中的可见 mesh 和实际 Spark 排序映射。[D 发布包及构建命令](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/e42156fbdf9e6289bc2487bb76687cdf4531e3c4/reports/DIY-D/round7/side/HANDOFF.md)

| 源帧 | 修正静态 SPZ SHA-256 | 当前物体 SPZ SHA-256 | 当前层点数 |
| ---: | --- | --- | ---: |
| 0 | e85aff2043f5c50e40f76567dd913dc363d0319b9cdb894662c025d9f1dddd54 | fdc98c0cdcfcf8ca3099f709de4d7ee667f22c6696bde619aaeea085efc7d3c8 | 365 |
| 25 | 24b731bbc9df0d60bac986677ebf13d0456bc8a2a1ddbd4f1c4b657cdc24ae98 | 535f9992122986e012579d617a7e4c90f227ebc4486ec5f2bafdcf92f7e85188 | 347 |
| 50 | 5a8d091f4f8bfe91e74246a211d6b555d72a7bcb00867cc60e6a0194861a4844 | d9e436e9a01f9c0c38c770c2f921c84c81ca1d62d55164e6c7aef5c2b0fc9904 | 394 |

| 22 cm 邻域测量支持，修正前→后 | 帧 0 | 帧 25 | 帧 50 |
| --- | --- | --- | --- |
| 已穿空的历史车尾命中 / 可查位置 | 0/0 | 207→12 / 207 | 244→12 / 406 |
| 当前车尾命中 / 实测位置，计入当前层 | 287→287 / 287 | 294→294 / 294 | 326→326 / 326 |
| 背景车道 | 934→934 / 934 | 934→934 / 934 | 928→928 / 928 |
| 墙或栅栏混合框 | 681→681 / 681 | 0→0 / 905 | 103→196 / 847 |
| 路边停车场混合框 | 143→143 / 143 | — | — |

原版和修正版使用完全相同的原始测量、已穿空条件、半径和矩形。静态几何仍受点数预算和视野遮挡限制；12 个残余邻域命中可能来自附近静态表面或未分离的车体。首帧没有历史可查。[修正前逐项计数](evidence/04-controls-before.json) · [修正后逐项计数](evidence/04-controls-after.json)

以下从 E 仓库执行。设 `$D71` 为固定 D 提交的源码根目录，`$RAW04` 为原始切片缓存。两份服务保持运行，两个审计写不同目录。比较程序校验 RGB 来源、相机世界矩阵、投影矩阵和 T_we，并保存逐像素差异及同范围裁切的对照图。

```bash
(cd "$D71" && OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 -B -m cfsd.geometry.road_clip "$RAW04" "$V/d-04-after" --split-lead-vehicle)
python3 -B -m cfsd.viewer.serve --offline --port 18979 --a-package "$A_PACKAGE" \
  --live-export "$V/d-04-after/scene" --final-cutoff-ns 5207869000
# 另开终端，保留上文 18976 的原版服务
MAPS04=e85aff2043f5c50e40f76567dd913dc363d0319b9cdb894662c025d9f1dddd54,24b731bbc9df0d60bac986677ebf13d0456bc8a2a1ddbd4f1c4b657cdc24ae98,5a8d091f4f8bfe91e74246a211d6b555d72a7bcb00867cc60e6a0194861a4844
node cfsd/viewer/tests/side_ghost.cjs --url http://127.0.0.1:18979 --lock "$V/c-lock.json" --maps "$MAPS04" --out "$V/after-04"
python3 -B -m cfsd.viewer.tests.side_compare "$V/side-c-lock" "$V/04-before-after" --after "$V/after-04"
python3 -B -m cfsd.viewer.tests.side_controls "$V/out/scene/web" "$V/d-04-after/scene/web" "$V/c-lock.json" "$V/controls-after.json"
```

## 本轮 Raw 0009

用 B `38f209164a8915bd48eae9975c00770b5e985218` 的 timed_replay 从相同的 observed 索引生成 41 批 CAM02/Velodyne/OXTS；SHA-256 为 `d6c0684354e2ee4b7bb3bb1a64e1a870dec5383997e394a2f90d52758d49cfba`。D 的 `session_follow` 与 `round71_raw` 在相同输入和 48,000 点预算下分别生成原版、分层版，按传感器就绪时刻发表三块地图。R6 延迟测试描述的六块旧地图另列，其截止定义、点数预算及中帧均不同。以下用 `$K` 指向第六轮 KITTI 0009（含 observed/、rig/），`$B6` 为上述 B 代码目录。[固定数据、许可和位姿](../round6/ROAD.md) · [D 对照清单](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/e42156fbdf9e6289bc2487bb76687cdf4531e3c4/reports/DIY-D/round7/side/raw09-fixed.json)

```bash
(cd "$B6" && python3 -B -m cfsd.sensors.timed_replay --input "$K/observed" --output "$V/raw-feed" --one-way-delay-ms 0)
(cd "$D71" && python3 -B -m cfsd.geometry.session_follow "$V/raw-feed" "$V/raw-before" --packed --warm-export --source-ready --voxel .075 --samples 7000 --points 48000 --checkpoint-every 20)
(cd "$D71" && python3 -B -m cfsd.geometry.round71_raw "$V/raw-feed" "$K/observed" "$V/raw-after")
# 在两个终端分别以 18980 / 18981 启动，SESSION 为对应路径
python3 -B -m cfsd.viewer.serve --offline --port "$PORT" --a-package "$A_PACKAGE" --live-export "$SESSION" --b-capture "$K/rig" --final-cutoff-ns 1317042510149705771
# PORT=18980 配 SESSION="$V/raw-before"，PORT=18981 配 SESSION="$V/raw-after/fixed"
node cfsd/viewer/tests/side_ghost.cjs --url http://127.0.0.1:18980 --out "$V/r7-09-before"
node cfsd/viewer/tests/side_ghost.cjs --url http://127.0.0.1:18981 --out "$V/r7-09-after"
python3 -B -m cfsd.viewer.tests.side_compare "$V/r7-09-before" "$V/09-before-after" --after "$V/r7-09-after"
```

### 世界侧视下的实际画面

三行依次使用曝光 0、25、50。左列是当前前视源相机，中列与右列均从同一已锁定世界侧视、相同时间的实际 WebGL framebuffer 读回。对照图统一裁切，底层原图为 960×420。单独关闭当前物体层，修正后首、中、末分别改变 171、91、121 个侧视像素，确认该层实际画出。旧 SPZ 含有旧车位点，修正后在模型层关闭的纯 DIY 中就能观察到差别。[修正前后同机位画面](evidence/04-before-after.jpg)

原始 04 的车体系侧视和 R6 Raw 0009 各跑三个独立页面，再在同一页面连续切首中末、暂停回看、重复中帧和恢复末帧。各 9 张读回的可见静态层均为 1，动态层均为 0，Spark 显示 UUID 对应当前快照。每个匹配读回的 RGB 差异像素均为零。[04 逐帧及节点记录](evidence/04-ego-audit.json) · [04 像素差](evidence/04-ego-pairs.json) · [R6 Raw 0009 像素差](evidence/0009-pairs.json) · [Raw 0009 同图切换画面](evidence/0009-pairs.jpg)

中帧局部图将车尾深度候选的中位世界坐标投到锁定的 960×420 侧视图。琥珀色数字是历史源帧号，青色 25 是当前帧号。两图取完全相同的像素矩形 [318,185,543,240]，最近邻放大三倍，标线止于测量位置下方。外观度量采用未加标线的原始读回。[中帧车尾位置放大图](evidence/04-van-detail.png)


## 录像时间与另一份切换实测

E 对原第五轮 `preview.gif` 解码，9 张 RGBA 哈希两两不同，每张计划停留 650 ms。源帧 0、25、50 的采集时间单调增加，源图哈希均不同。本次 SPZ 浏览器读回不经过视频编码。G 原录像的 PTS、场景身份、SPZ 和相机矩阵尚未取得，个人机复验需同一源片段、相机和画布，逐帧对齐 PTS 后再比较。[解码结果](evidence/r5-gif.json)

D 在 `fe2ed94e129497a0bca445f1fb86dced91586782` 发布另一轮固定 bundle 读回。在修正版世界侧视首次顺序切到末帧时，其画面与自身单载有 5,903/403,200 个 RGB 像素不同，恢复实时后为零。E 将 D 的切换 PNG 和本机单载逐像素复核，差异全部位于有几何的区域，1,017 个像素至少一通道相差超过 16。两个相机矩阵差低于 1e-12，双方的单载 PNG 哈希完全相同。D 该次也只有一份静态和一份动态 mesh。单次差色的具体来源仍需单独验证，不能归为车辆重复挂载。[D 的场景、节点、对照和命令](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/fe2ed94e129497a0bca445f1fb86dced91586782/reports/DIY-D/round7/side/REPLAY.md) · [D 实际图差](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/fe2ed94e129497a0bca445f1fb86dced91586782/reports/DIY-D/round7/side/comparison.json)

Raw 0009 第七轮的两份导出均完成 9 次浏览器读回。每种加载方式与自身单载的画面逐像素相同。三个截止的修正静态 SPZ 与其原版静态 SPZ 均逐字节相同；前两个时刻无当前物体层，末帧新载入 62 个实测物体点。末帧修正前后相差 125 个 RGB 像素，104 个像素在单独关闭当前物体层后至少一通道改变超过 1。D 的同批点云核对中，末帧 139 个当前 ROI 测量位置从 0 到 139 个获得支持，背景仍为 8,661/17,581。该片段此预算的 121 个历史候选在旧图已为零命中。[E 双端实读哈希](evidence/0009-rebuilt-sha256.json) · [逐次像素](evidence/r7-0009-before-after.json) · [同机位对照图](evidence/r7-0009-before-after.jpg) · [D 源测量](evidence/D-0009-fixed.json)

## 960×420 浏览器验收与失败轮次

世界侧视在旧图和修正图各完成 9 次读回。同 SPZ、截止和姿态下，顺序切入首中末、回看、重复选择、恢复末帧的每通道最大差都为零。更换成 D 的修正图后，同机位的首中末有 122、3,513、3,945 个 RGB 像素改变。修正图的每次读回都只有一个可见 iframe、一个 Spark renderer、一份静态和一份当前物体 mesh。切换后的缓存最多两个 iframe，后台 iframe 隐藏并停绘。动态 mesh 的 2,048 是分配槽位，真实当前物体分别只有 365、347、394 点；三份物体 SPZ 的 HTTP 响应逐字节匹配。历史中帧和恢复末帧均校验对应源曝光、T_we、投影和相机世界矩阵。[旧图节点及响应](evidence/04-world-before-audit.json) · [修正图节点及响应](evidence/04-world-after-audit.json) · [匹配的像素及作图范围](evidence/04-before-after.json)

高分辨率的软件浏览器并行运行期间，两次 30 秒的诊断排序等候返回 `Error: Side-view sort did not settle`。以 120 秒诊断时限复跑，上述两套完整测试均通过。这个时限只用于取证；真实用户可见的性能另见 RESULT，不用诊断的等待时间推算 FPS。D 的 bundle 驱动另一次在旧诊断时限下切到末帧与单载相同，随后回看也出现同一等待错误。[旧图失败命令和原错](evidence/side-sort-timeout.txt) · [修正图失败命令和原错](evidence/side-sort-timeout-corrected.txt) · [D 驱动原错](evidence/d-bundle-first-timeout.txt) · [D 的差色复算](evidence/D-switch-readback.json)

将 D 的原始驱动固定到 `fe2ed94e129497a0bca445f1fb86dced91586782`、E 服务固定到 `bbdc45e3f3aa69bb1c9b721215f4af021bae5dbd` 后，以相同的 bundle 模式、完整九快照发布目录和 C 世界机位跑完六次读回。顺序末帧与新开末帧、恢复末帧与新开末帧、历史中帧与顺序中帧的 RGB 差异均为零。D 原报告中的一次差色仍保留为未闭合的间歇现象，E 未观察到重复可见节点。[E 复跑 D 原始驱动的六份读回](evidence/D-bundle-E-rerun.json)

```bash
git show fe2ed94e129497a0bca445f1fb86dced91586782:cfsd/geometry/tests/round71_side.cjs > "$V/d-fe2ed94-side.cjs"
# NODE_PATH 可指向包含 playwright、pngjs 的私有依赖目录
node "$V/d-fe2ed94-side.cjs" http://127.0.0.1:18979 "$V/d-repro-new" "$V/c-lock.json"
```
