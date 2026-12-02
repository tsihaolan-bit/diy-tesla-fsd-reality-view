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
