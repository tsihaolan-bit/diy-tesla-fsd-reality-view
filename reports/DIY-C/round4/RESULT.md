# DIY-P0-C-004 · 留出预测、侧相机收益与画质对照

**Agent C 已在云端 CPU 跑通 B 观测／独立留出 → D 增量点云 → C 同视角评分 → E 离线观察台。** 各项均以关闭增强的基础几何起跑。公开渲染室内样例在近同视角有毫米级中位误差，但全图交集只有 5.03%；真实道路双扫有 72 个共同像素，不能据此估计整幅道路画质。合成转弯路线加左相机后，0.12 m 体素的全图覆盖从 26.91% 升到 34.30%，共同支持像素上的 P95 没有改善。

| 数据线 | 评测输入 | 有效参考 | 投影支持 | 交集 | 交集深度中位／P95 |
|---|---|---:|---:|---:|---:|
| 真实道路，Argoverse 2 | 两次真实 LiDAR 扫描，1550×2048 针孔栅格 | 11,419（0.360%） | 11,361（0.358%） | 72（0.00227%） | 0.984／39.395 m |
| 室内，Open3D Redwood 渲染小样 | 四帧建图，RGB-D 00004 留出，640×480 | 269,051（87.58%） | 15,996（5.21%） | 15,458（5.03%） | 7.42／35.35 mm |
| 程序合成，30 秒转弯路线 | 前视／前＋左 × 两档体素 × 9 个截止 × 3 个固定评测机位；另测 B 第四轮移动留出相机 | 独立解析渲染 | 按机位与体素分列 | 两配置共同有效集另计 | 见合成对照表 |

分母为该行完整栅格。零深度为未知；重叠指投影和测量均有正深度。相同程序以整数像素中心、米制光轴 Z、每射线最近点进行评分，完整交集保留所有误差。另将 |预测－测量| ≤ 0.05 m 标为表面一致、预测更远标为后方遮挡、预测更近标为前景冲突。误差样例和原始分母均可复核。[室内正式评分](evidence/indoor-b-d.json) · [道路评分](evidence/road.json) · [合成逐项对照](evidence/pairs.json)

## 领取、首发与复跑

任务单 `145d985bf13349da1332dff20bf3d0f616075626`（v4.0）；开发基线 `17f838caadff97707a842265549ecec72481f875`；成果分支 `exec/diy-c-enhance`。首包用 D 融合函数直接从 ZIP 生成留出评分，在 `95b48068ff3e874e062256392c5688cb436b1835` 提前推送。第二批 `1fe2ffc2ee6472f1af07198dfe78fbbaf176c6f9` 提供 E 可打开的图层包。整段程序及证据提交为 `ee12da3c9030284fbe149b5d1cff5d5c1040b862`。正式 B/D 源标注、KITTI 单帧、D 原生七快照和 E 实时评测控件的追加交付为 `a5f46aa43707df9e218141287df72de58cda24ef`。最终报告提交用 `git log -1 --format=%H -- reports/DIY-C/round4/RESULT.md` 读取。[首包命令](HANDOFF.md) · [本轮变更文件清单](FILES.txt)

从 C 成果分支根目录执行。个人 Isaac、ROS 和 GPU 均非云端复跑依赖。已验证 Python 3.12.14、NumPy 2.3.5、Pillow 13.0.0、PyArrow 20.0.0、Playwright、系统 Chromium 156，另需 Git、Bash、curl、tar、unzip、npm。E 官方浏览器测试使用 Node Playwright 1.59.1，可用 C4_PLAYWRIGHT_NODE 指向现有私有依赖。选用新输出目录，单线程 BLAS/OMP。脚本将缺少的 PyArrow 和 JS 依赖放在私有目录内。已有准确版本时可设置 C4_ARROW 和 C4_NODE_MODULES 指向私有缓存，可用 C4_PORT 更改本地端口。

```bash
bash cfsd/enhance/round4_replay.sh /tmp/cfsd-c4-new
# 已有官方小 ZIP 时可将其路径作为第二个参数
cmp /tmp/cfsd-c4-new/early/score.json reports/DIY-C/round4/indoor.json
cmp /tmp/cfsd-c4-new/indoor-final/score.json reports/DIY-C/round4/evidence/indoor-b-d.json
cmp /tmp/cfsd-c4-new/road-score/score.json reports/DIY-C/round4/evidence/road.json
diff -qr /tmp/cfsd-c4-new/viewer reports/DIY-C/round4/viewer
(cd reports/DIY-C/round4 && sha256sum -c SHA256SUMS --status)
```

快速看已发布的四组图层可进入下列目录启动本地 HTTP，再打开 `http://127.0.0.1:8765/`。同一命令将目录换成复跑产出的 indoor-final 或 road-score 即可看室内、道路的本地私有图层。每个面板可独立挑选原片、几何、留出观测或掩码。[合成图层包](viewer/index.html) · [E 关联清单](viewer/layers.json)

```bash
python -m http.server 8765 --bind 127.0.0.1 --directory reports/DIY-C/round4/viewer
```

## 真实道路 · 两次扫描

实际使用 Argoverse 2 Sensor 官方 API 仓库内 Pittsburgh 测试片段 `7fab2350-7eaf-3b7e-a39d-6937a4c1bede`。两个堆叠的 Velodyne 32 线激光雷达提供已运动补偿至各扫起点的车体系 XYZ；用官方 city_SE3_egovehicle 的精确匹配位姿和 egovehicle_SE3_sensor 标定，在 ring_front_center 的理想校正针孔栅格投影。真实时间为 315966265259836000、315966265360032000 ns，间隔 100.196 ms，位移 0.0663 m。首扫 99,229 个点作为预测；次扫 99,466 个点只在评分时读取。两扫均在留出时刻的同一相机坐标系做 z-buffer。没有相机照片，页上的强度显示来自激光反射。此次只读取两扫、K、外参和位姿五个文件。[实际数据目录](https://github.com/argoverse/av2-api/tree/b7321d1f71f6ce0ecdd151f4f2b648338c191edd/tests/unit/test_data/sensor/test/7fab2350-7eaf-3b7e-a39d-6937a4c1bede) · [传感器和运动补偿定义](https://github.com/argoverse/av2-api/blob/b7321d1f71f6ce0ecdd151f4f2b648338c191edd/src/av2/structures/sweep.py)

72 个重叠像素占有效参考的 0.631%。其中 13 个落在 5 cm 一致范围，29 个在已观测表面后方，30 个存在前景冲突。像素 (704,1039) 的首扫预测 28.84 m、次扫观测 77.49 m。3,163,039 个没有预测的像素保持未知。**PASS**，短基线真实道路留出深度链路。**FAIL**，未取得可用的 10–30 秒连续道路小段；本次两扫仅 0.100196 秒。**未测**，道路 RGB 跨时刻画质、长期漂移、稠密真值和真实道路侧相机收益。KITTI Raw 的公开 S3 地址及区域域名均返回 `Tunnel connection failed: 403 Forbidden`，因此使用上述可核实的官方片段。

Argoverse 数据和文档按 CC BY-NC-SA 4.0，归属 © 2018–2022 Argo AI, LLC；API 按 MIT。本项目的个人测试只发布方法、汇总数和指纹，原始扫描与派生媒体在本地复现。[官方条款](https://github.com/argoverse/user-guide/blob/bb06d901dcc914629f26cebfb7f0f01fec470276/guide/src/terms_and_conditions.md)

### KITTI 单帧定性对照

固定 B/D 最终交付，从 MMDetection3D 固定版的 KITTI Object Detection 000008 实际读回 CAM2 彩色照片、Velodyne HDL-64E 扫描与 lidar2cam/lidar2img 标定。17,238 个点中有 17,209 个投影入图，z-buffer 留下 17,107 个实测像素，448,643 个像素未测量，D 得到 8,648 个几何点。用 E 可打开的本地 kitti-review/index.html 在相机原片、基础几何、激光测量支持与未知间切换。本帧没有曝光时钟、世界位姿或第二帧，未计算跨时刻深度／RGB 分数。数据使用 KITTI 的 CC BY-NC-SA 3.0；公开报告只交命令和哈希。[实际样例](https://github.com/open-mmlab/mmdetection3d/tree/fe25f7a51d36e3702f961e198894580d83c4387b/demo/data/kitti) · [B/D 实物读回](evidence/release-check.json)

## 室内 · Redwood 00004

只读取 SampleRedwoodRGBDImages 的配对清单、PrimeSense 内参、odometry.log 和五组配准 RGB／深度，预制 TSDF 点云未解包。深度原始单位毫米，K 为 fx=fy=525、cx=319.5、cy=239.5，文件为列主序。odometry.log 给出 camera-to-world；投影时组合 D 局部世界到源世界的变换，再逆变换到评测相机。正式 B 入口对文本舍入的旋转作正交化。B 最终核实五帧来自 **Augmented ICL-NUIM living-room1 公开渲染室内序列**，PrimeSense 为模拟针孔标定。参考深度取自随包提供的注册观测 PNG。10 Hz 为演示安排，原始曝光时钟未知。[数据集出处与合成来源核验](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/3c2353bb67bbac948759522b62a7aa6044884ce1/reports/DIY-B/round4/RESULT.md)00003 到 00004 仅平移 2.51 cm。[官方包](https://github.com/isl-org/open3d_downloads/releases/download/20220301-data/SampleRedwoodRGBDImages.zip) · [B 数据说明](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/3c2353bb67bbac948759522b62a7aa6044884ce1/reports/DIY-B/round4/RESULT.md)

正式建图使用修正合成来源后的 B 清单与 D 末版会话，融合 B 的四个观测，D 第四轮末块产生 16,609 点，公开 SPZ 指纹与 D 的交接一致。C 在该快照后读取 B 隔离的 reference.json，核对数据集、源帧清单、原始 K、世界恢复变换和轴向深度。首包直接用未正交化的源文本和浮点云得到 15,997 个投影像素；正式通路为 15,996 个，两者与有效参考的交集同为 15,458。当前 B/D 双方均复现 16,609 点；任务单早期对照是 16,608 点。[直接评分](indoor.json) · [D 末块及复核证据](evidence/crosscheck.json)

| 区域 | 像素 | 深度结果与具体位置 |
|---|---:|---|
| 有效参考与预测交集 | 15,458 | 交集占有效参考 5.75%；RGB 8 位通道平均绝对误差 4.73 |
| 表面一致，±5 cm | 14,815 | 单独统计，未用于筛掉主评分中的大误差 |
| 有效参考深度边缘 | 420 个交集像素 | 四邻域跳变超过 0.5 m；交集边缘 P95 为 1.192 m，RGB MAE 10.31 |
| 后方遮挡 | 383 | (61,121) 预测 2.625 m，观测 1.370 m；把该预测画在前表面会穿透 |
| 前景冲突／重影候选 | 260 | (57,16) 预测 1.354 m，观测 2.602 m。此处是深度边缘，单帧无法确认运动成因 |

样例 ZIP 未附媒体再分发许可。按原作者要求引用 Choi、Zhou、Koltun 的 CVPR 2015 论文《Robust Reconstruction of Indoor Scenes》。公开材料保留来源、命令、数字和哈希。Open3D 的库许可证与样例媒体权利分别登记。

## 合成回归 · 侧相机与两档体素

**共同转弯记录。** B v2 full，种子 42002，30 秒、300 槽，双相机为前 293＋左 300 次曝光，左机偏移 7 ms，前机缺槽 125–131。两组使用相同的全部前机输入、位姿、0.1 s 时钟、D 收包实现和点数上限，每组分别跑 0.12 m、0.20 m。评测截止固定为槽 0、49、100、124、125、132、179、200、299 加 7 ms，每次独立生成 follow、side、bev 三幅 64×40 真值。信息尚未到达时选取同配置最近已发布几何，保留其真实年龄；缺帧没有填造。输入和评测目录分开，评分验证了 K、外参、来源和截止。

| 体素／输入 | 全图支持／69,120 | 放弃像素 | 共同支持／其中真值有效 | 共同有效集深度中位／P95，m | 再次显露覆盖／419 | 残影候选 | 30 秒回放耗时／峰值 RSS |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0.12 m 前 | 18,600（26.91%） | 50,520 | 17,560／15,714 | 0.0144／4.423 | 289 | 1,184 | 9.67 s／42,904 KiB |
| 0.12 m 前＋左 | 23,710（34.30%） | 45,410 | 17,560／15,714 | 0.0143／4.439 | 289 | 1,184 | 14.50 s／50,892 KiB |
| 0.20 m 前 | 17,073（24.70%） | 52,047 | 16,361／14,619 | 0.00368／3.473 | 256 | 1,033 | 6.56 s／41,400 KiB |
| 0.20 m 前＋左 | 22,107（31.98%） | 47,013 | 16,361／14,619 | 0.00368／3.473 | 255 | 1,033 | 13.01 s／48,484 KiB |

“再次显露”要求上一评测截止看见运动体、本次相同像素看见更远至少 5 cm 的背景。残影候选要求预测与任一历史已见运动体的深度相差小于 10 cm、背景现在更远超过 25 cm，并排除当前仍在运动体上的像素。此口径只能在固定相机及独立合成标签上验证。同一场景点出现在不同时间或视角时会分次计数。0.12 m 的双机多支持 5,110 个像素，约增加 7.39 个百分点，却没有减少固定机位上的残影候选。D 正式发布的双机 ZIP 与 C 独立会话共有五个同截止、同参数快照，50 个 PLY、RGB、支持和深度文件逐一哈希一致。[逐时刻、逐机位结果](evidence/pairs.json) · [逐批原始记录](evidence/logs)

**第四轮原生移动留出相机。** B 新生成无缺帧的双布局，分别有 300／600 次映射曝光，评测机位独立、比前机晚 12 ms。C 逐帧确认两配置的 300 张前视 RGB、深度、位姿与时间戳一致，并核对两组留出深度哈希。经 B timed_replay 实际投递后，D 正式增量实现以两档体素分别处理 300 批，每组七个几何截止，共 28 个与留出观测对齐的评分。0.12 m 下最后一帧的共同有效集有 1,564 像素，前／前＋左 P95 分别为 0.106／0.108 m；0.20 m 时共同有效集只有 825 像素，两组 P95 均为 0.712 m。D 最终发布的逐批双相机整段与 C 独立构建的全部七个截止逐个对照：各自的 static.ply、follow 深度、RGB 和支持掩码共 28 个文件哈希一致。数据源、留出哈希、时钟、各组处理成本独立登记。[移动相机逐帧结果](evidence/native.json)

**CPU 默认建议。** 在本次 64×40、10 Hz 路线优先用 0.12 m，侧机可用时一起融合；两次独立运行均保留更多有效样本，移动相机末帧的尾部误差也较小。点数或内存紧张可切到 0.20 m，同时显示未知区域和实际几何年龄。0.12 m 双机在该次运行的单批 P95 为 50.39 ms，0.20 m 双机为 110.61 ms，较粗体素并未保证每批更快。两档在此输入下均未触及点数或采样上限。更高分辨率的吞吐、驾驶场景的安全边界以及真实传感器的动态去影不能从这里外推。

## E 图层、增强与个人电脑待测

- **PASS，实际联调。** E 第四轮观察台读取 D 的 7 个正式快照和 C 的可选增强。Chromium／SwiftShader 在本地解码 C 的 41 个面板资源；E 在侧视同一快照上渲染 112 个修复像素、0 个补全像素，两张输出 canvas 的整图 RGBA 哈希与 C 独立合成一致。关闭 AI 后仍能切换到俯视，E 的渲染器报告 24,856 个活动 splat、零错误。[浏览器实测](evidence/browser.json) · [合成数据截图](evidence/e-synthetic.png)
- **PASS，E 原生评测控件。** E 在 9def0ae 直接接入本组 viewer/layers.json。用 E 自己的 /sync 实时页面和官方浏览器用例，按实际 snapshot、截止和几何 PNG 哈希联接槽 125 侧视，对基础几何、独立参考、支持、未知、可选 AI、修复和补全七层逐个解码。关闭后成功切换三维视角；打开 AI 后回看另一截止，产生 review_layer_fallback 并隐藏旧图。外网请求和页面错误均为 0。[E 事件](evidence/e-live.json) · [E 原生控件截图](evidence/e-live.png)
- **PASS，失败回退。** 九个侧视快照分别运行 off／mock／timeout，B 验证器读回 27 份结果。off 全部返回基础几何；mock 有 8 帧变化，1 帧无可应用修复；总计修复 842 像素、补全 0 像素。修复表示有观测支持处的颜色变化，补全表示支持外的变化；无可靠运动标签时保守处理。九次超时均返回原几何，在途旧任务均失效。NF 和 Difix 的单帧序列契约已通过 off 模式读取，缺权重的预检均以退出码 2 结束，降级分别为 off、nf，真实显存字段为空。20 个单元测试全部通过。[三路验收](evidence/audit.json) · [预检](evidence/crosscheck.json) · [测试日志](evidence/tests.txt)
- **个人电脑待测。** 在有权使用的本机单 GPU 上，用实际尺寸匹配的 RGB、轴向深度、K、T_cw 和掩码准备一段固定视角序列。先用 `python -m cfsd.enhance.laptop_v2 SEQUENCE NEW_OUT --mode nf --weights LOCAL_NF` 做资源预检；有授权权重和硬件后才加 `--execute`。Difix 另给 `--model LOCAL_DIFIX_BASE --difix-src LOCAL_PIPELINE`。从 384×216 起测，记录实际峰值 allocated／reserved、首帧和稳态延迟、断连／切视角回退，以及支持内修复、支持外补全是否被正确标识。GPU 真实推理、个人 Isaac 录包和跨时刻实拍 RGB 画质本轮均**未测**。若需要独立验证个人路线，提供带准确相机标定和时钟的映射 RGB-D、位姿及单放的留出 RGB-D；此次云端验收已完成。

## 版本、哈希与边界

| 实际来源 | 固定提交／输入哈希 |
|---|---|
| B 二轮生成／第三轮准入 | 23bee7a80ff6e35a035eb8e0d43dc34d2b79660e ／ bc5b21b94b1dcf8b485353845413906d14172e02；full SHA256SUMS 为 1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad |
| B 第四轮 Redwood／原生双布局 | 3c2353bb67bbac948759522b62a7aa6044884ce1 ／ da100b3c4061b4b0243e6bc591fb2bfeae9fbf01；新双机映射／留出 SHA256SUMS 为 51cda24d6318fbd17dbc1557b3dd63450fd48525e03ede4312f2504306d71034 ／ bf173d10edb125d851e9d0a799b7f8acb02679472d04b1c197dcef957a1c58d6 |
| D 首包函数／本轮会话／本轮正式交付 | 3cc552e3704b8209f95459f231e680561ff50c42 ／ 5fa74a304acedd5af5ceb2c9d0309c741d079e75 ／ 685d9c4a5a62f5afe32a7f6100243125cf38eb51；dual-30.zip 为 7064834648329e2419f60f03f6c6be422ce50a87f81c0a990a5b48585a79292e |
| B/D/E 末版追加联调 | B 3c2353bb67bbac948759522b62a7aa6044884ce1、D 49e3e865990d17ca057ccd5c7923146bf4f9a1a3、E 9def0aef4e82a1ec6a926d1908b94a0f238b7208；D 原生双机 ZIP 为 d05044f3984acd4afc4ecd36c07bd07df8466ac0c1a681eafd865cecd63b3f2d |
| E 观察台 | 1c03868fcab345db8121c1737a2211e72ec7505f；正式路径实测的渲染器与像素哈希见浏览器证据 |
| Redwood | 官方 ZIP SHA-256 为 4f161ba04d81cbe628fc69dac20552749f1b255b0090fe51c766e5d02355937b，MD5 为 43971c5f690c9cfc52dda8c96a0140ee；B 规范化 Rig 清单 57f31465b8c713f7880d7a9e979d62ebc89f9347ead7a71ed3c1616c13247831，留出目录清单 61ff2cb68e319b87a0368fd74704ed3fa9ecb451191e9c48faa4d05ac29c1428；D 末帧 SPZ 为 dadbe93f40cf99098708bfb8c73b3f99bf2b43b26803471fb0471c7e1fb217f3 |
| 道路五文件、私有媒体与公开交付 | [道路输入原始文件哈希](evidence/road.json) · [私有派生输出哈希](evidence/private-output-sha256.txt) · [本轮完整报告目录哈希](SHA256SUMS) |

CPU 阶段的墙钟时间、user、sys、峰值 RSS 和退出码按子进程记录。运行时间、系统分配的绘制事件时刻、浏览器截图与进程 RSS 会随机器负载变化；逐像素深度指标、输入文件字节与图层哈希用于判断复现。一次完整独立复跑中，室内 D 重建 4.51 s／79.8 MiB，留出评分 0.53 s／45.6 MiB；道路两次稀疏投影及评分 2.30 s／244.1 MiB；第四轮原生四配置及评分 36.98 s／51.1 MiB。报告的 GPU 显存未用进程 RSS 代替。[分段原始记录](evidence/timings.jsonl) · [包含最终 KITTI 与 E 原生控件的全新目录复跑日志](evidence/final-run.jsonl)

**阻塞及修正。** 当前环境访问 KITTI 官方对象存储遭 403；可复验命令为 `curl -fI https://s3.eu-central-1.amazonaws.com/avg-kitti/raw_data/2011_09_26_drive_0001/2011_09_26_drive_0001_sync.zip`。浏览器首次打开本地文件遇到 `Page.goto: net::ERR_BLOCKED_BY_ADMINISTRATOR`，改由仅绑定 127.0.0.1 的本地 HTTP 服务完成核验。首次 E 只读检出少了 viewer/viewer3d.html，已在脚本固定提取。配对汇总曾报 `TypeError: dict() got multiple values for keyword argument 'common'`；已分开计数与误差字段。D 流中的 has_snapshot 表示已有可用快照；第一次将它当作本批发布标志遇到 `TypeError: 'NoneType' object is not subscriptable`；已按本批 snapshot 字段消费并全段复验。最终 CPU 工程验收无失败；上述道路长片、道路 RGB 跨时刻留出和真实模型仍缺测试条件。

DIY 代码沿用根 LICENSE／NOTICE，合成渲染及图层来自工程授权程序。NumPy 为 BSD-3-Clause，Pillow 为 HPND，PyArrow 与 Playwright 为 Apache-2.0，Three.js 与 Spark 为 MIT。所有新依赖和中间产物均在私有目录，未写入共享依赖、正式前端、main、任务分支或相邻成果。相对第三轮基线的每笔变更限于 cfsd/enhance/、reports/DIY-C/round4/。从原始发布 f85a15bfb09632c1699358f60fde584cc8795bbe 起的累计变更限于 Agent C 专属代码和报告；历轮报告保留，冻结底座 251 个文件均核验通过。[冻结校验](evidence/freeze.txt)
