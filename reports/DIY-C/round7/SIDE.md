# KITTI 04 侧视车辆与静态背景

正式任务 DIY-P0-C-007 v7.1，任务提交 8778786e27e8236cb0fd9c74fa99651e49b17ba8。C 在私有 CPU 上重建 D 的几何、复验 E 的 Viewer，评测机单独保存真值。原始快照、世界机位和源画面的 ROI 已在 D 修复发布前固定。[预登记条件](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/e94f0cc5f4fe2718c94c4ae5f7a692888ca40ee7/reports/DIY-C/round7/ghost-lock.json)

## 复跑与输入

从 C 成果分支根目录执行。Python 需要 NumPy、Pillow 和 SciPy；浏览器使用 Chromium、Node/Playwright、Three 0.180.0 和 Spark 2.4.0 的私有离线目录。命令重建两段几何、验证发布哈希并生成浏览器诊断。可在命令末尾追加已有的 KITTI 04 工作目录（含 raw 和 out）与 B 的 0009 工作目录（含 observed 和 rig）。省略时只取固定小片段。

```bash
bash cfsd/enhance/round7_ghost_replay.sh /tmp/c7-side "$NODE_MODULES"
```

在输出目录看 layers/04-quality.json、layers/layers-{04,09}.json、pixels04/single-{0,1,2}.png、pixels09/pixels.json。before04/、after04/ 分别保留每个场景的原始 framebuffer、相机和投影矩阵、图层身份与实时时间记录。预注册世界机位 eye=(34,-70,15) m，target=(48,0,0.2) m。固定画布 960×420；每次比较绑定同一原片、截止、车体矩阵。KITTI 04 使用原始 CAM02、同号 Velodyne、P2/Tr 和 04.txt 里程计。Raw 0009 使用 CAM02/03、Velodyne、OXTS 米制位姿及原始标定。媒体和派生图像署名 Andreas Geiger、Philip Lenz、Raquel Urtasun 等，按 KITTI CC BY-NC-SA 3.0 使用。[KITTI 条款](https://www.cvlibs.net/datasets/kitti/) · [固定小片段](https://github.com/aziz-hamadi/3D-scene-reconstruction-using-camera-Lidar-with-KITTI-dataset/tree/00bc059cab648642c9862d2070f3069460d6c45e/KITTI_SAMPLE)

| 同一快照 | 截止 ns | 原始静态 SPZ SHA-256 | 修复静态 SPZ SHA-256 | 当前车辆 SPZ SHA-256 |
|---|---:|---|---|---|
| 000000 | 0 | 69aeddb8a6e673d1b72e02d0cf8b0bab0fb2099af39469f055a26f634bf51405 | e85aff2043f5c50e40f76567dd913dc363d0319b9cdb894662c025d9f1dddd54 | fdc98c0cdcfcf8ca3099f709de4d7ee667f22c6696bde619aaeea085efc7d3c8 |
| 000025 | 2604383000 | 7634d3f187259fdbd5afd118a40c4b92dd1eafa765aecebdef9b5d3ac92361b1 | 24b731bbc9df0d60bac986677ebf13d0456bc8a2a1ddbd4f1c4b657cdc24ae98 | 535f9992122986e012579d617a7e4c90f227ebc4486ec5f2bafdcf92f7e85188 |
| 000050 | 5207869000 | 578b2ad001316aee04e72b3a7c48a673b44348cfc285da2924c6cf3c18e36a60 | 5a8d091f4f8bfe91e74246a211d6b555d72a7bcb00867cc60e6a0194861a4844 | d9e436e9a01f9c0c38c770c2f921c84c81ca1d62d55164e6c7aef5c2b0fc9904 |

## 独立归因与修复

基线 D 6713726fbb082ab544e92b2d177e1016c53b369d 把连续观测累积进静态层。C 在原片白色前车面板上取固定种子像素，用激光中值深度定位表面，按 P2/Tr 与里程计转入世界坐标。0–50 帧车尾中心沿前向由 21.89 到 88.80 m。原版中、末快照在旧车位的多处回波均与当时的车尾一致；当前源曝光分别有 207、190 个旧点落在当时已贯通的测距射线前方。C 的独立对照只从原 SPZ 中移除距历史实测面 ≤0.15 m 且离当前车身 >3 m 的点，其他属性逐字节核对。末帧该方法仍有 73 个旧车位投影像素。正式 D 修复从融合入口分开当前车辆与静态背景，末帧降到 2 像素。[C 单变量对照](evidence/c-ablation.json) · [D 的发布与复跑](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/e42156fbdf9e6289bc2487bb76687cdf4531e3c4/reports/DIY-D/round7/side/HANDOFF.md)

| 04 源帧 | 独立旧车位投影像素，前 → 后 | 旧车位内几何点，前 → 后 | 当前车被保留的实测回波 | 独立留出整图 MAE，前 → 后 | 留出有效配对，前 → 后 |
|---|---:|---:|---:|---:|---:|
| 0 | 0 → 0 | 0 → 0 | 287/287 | 2.158 → 2.166 m | 758 → 763 |
| 25 | 159 → 3 | 1,950 → 6 | 294/294 | 2.724 → 0.653 m | 1,004 → 919 |
| 50 | 193 → 2 | 2,658 → 6 | 326/326 | 1.417 → 0.401 m | 2,179 → 2,051 |

旧车位区域从时间留出帧 4、9、… 的车身回波独立取得。取横向和高度的第 5–95 百分位、纵向中心前后 2.2 m，剔除距当前中心不足 6 m 的位置。虚拟侧视用 60° 垂直视场，统计最近可见点中心落入这些三维区域的像素；区域可能含静态点，数字不等于完整车体实例数。当前车保留率是实测表面在 0.15 m 内找到当前物体点的比例。相机深度用稀疏光轴 Z 和最近可见点；覆盖变化会改变 MAE 的分母。源和独立帧配对分别为 0/4、25/29、50/49，末组是独立曝光的回顾性检验。虚拟侧视没有同步实拍真值。[逐帧深度与覆盖](evidence/04-quality.json)

末帧当前车图层含 394 个点，静态层保持 120,000 个点。首帧场地左侧疑似停放车辆混合框的 138/143 个有效深度配对和 0.00068 m MAE 均保留。末帧独立留出的标线框保留 101/933 个配对，MAE 由 0.164 降到 0.088 m；围墙框从 8/852 到 9/852，MAE 0.0352 → 0.0359 m。中段留出围墙框的测距配对为零。第 29 帧的车辆框修复后仍有 6.46 m MAE，预测随后运动的位置仍失败。该分层只表示快照当时的车辆；本次没有用插帧或模糊处理补足空洞。

## KITTI Raw 0009 回归

复跑 D 的 41 包 CAM02 与 fixed/high 两档（48,000/120,000）。三份静态和三份当前车辆 SPZ 均逐档匹配发布哈希。固定档末帧保留原静态文件，另有 62 点当前车辆层。独立 CAM03 第 40 帧停放车辆框两档均 0 个深度像素变化，固定档保留 989 个配对、MAE 2.365 m，高密档保留 1,425 个、MAE 3.065 m。第 20 帧杆与路缘在固定档无深度配对。9 个双重留出时刻上，把末帧两层回投所有时刻的固定档深度 MAE 为 2.7971 → 2.8038 m，高密档为 2.9284 → 2.9282 m。第 50 帧位于严格共有窗外，单列为端点诊断。B 的独立同步/运动见证程序也已在同一批原始文件实跑，输出与 B 发布项哈希一致（b5678e08bf39a27802d04afc64ea659458061b0dfafecaf6377d554d4af946bc）；两段各 41 张建图 RGB、41 份扫描，重复数均为 0。[双档 CAM03 结果](evidence/09-quality.json) · [B 见证与轨迹](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/68b23f033cb7a7f611b20634dc1c7fb1477e5c50/reports/DIY-B/round7/SIDE.md)

在同一组深度配对上，04 的 4/29/49 号留出分别有 747、809、1,931 个可比较像素。首组前后 MAE 同为 2.096 m，中组从 0.576 到 0.535 m，末组从 0.505 到 0.381 m。B 的同步校验在两段均复现，04 白色前车首末移动 66.91 m，0009 停车对照的表面中心变化 0.52 m。第五轮交付的 preview.gif 在 C 本机逐帧解码，9 张 RGBA 哈希各异，每张显示 650 ms；固定截止的新页面本身就能看到多个旧车位，独立于 GIF 播放。G 原录像的 PTS、源片段、SPZ 和机位仍待核实。[逐帧 GIF 哈希](evidence/c-ablation.json) · [同步校验](evidence/sensor-replay.json)

E 的最终 04 世界机位读回共 18 张，原版、分层版各 9 张。C 复验了单独加载、依次切入、回看中帧、重复中帧与恢复末帧，记录详情及未通过的早期逐像素对照见 [RESULT.md](RESULT.md#单载切换和录像归因)。[首帧同机位前后图](side/kitti04/single-0.png) · [中帧](side/kitti04/single-1.png) · [末帧](side/kitti04/single-2.png)

末帧原始 framebuffer 未裁切文件也随报告发布。逐像素开关当前物体层保留同一静态地图，可用来辨认可归到当前车辆的部分。[原版](side/kitti04/last-before.png) · [修复后](side/kitti04/last-after.png) · [修复后关闭当前车辆层](side/kitti04/last-vehicle-off.png)
