# 公开真实采集回放

两段来自独立采集。浏览器使用 CPU SwiftShader、126×78 绘制缓冲。逐一解码建图原片，校对帧 ID 与原曝光时间，隔离留出。首、中、末和侧视记录有/无 Spark 的帧缓冲 RGB 差异。断开本地 HTTP 后保持中块的原片、相机和几何截止。恢复连接后保留暂停位置，点击恢复实时回到已收末块。

| 采集 | 可用窗口、输入 | 首、中、末原片及变化像素 | 中块侧视 | 恢复实时 |
| --- | --- | --- | --- | --- |
| KITTI Raw `0009` 真实道路 | 共有 5.155388179 秒，相机首尾 5.171943424 秒。41 原片、10 留出、6 块。 | `kitti-0009-0000` 1,034，`kitti-0009-0030` 3,538，`kitti-0009-0050` 3,780。 | 5,182 像素，按键后 10.378 秒。 | 同末片，3,780 像素。 |
| IntRoLab `stereo_outdoorA` 室外移动机器人 | 14.873281956 秒。96 原片、24 留出、13 块。 | `outdoor-a-0000` 1,801，`outdoor-a-0060` 9,063，`outdoor-a-0118` 9,314。 | 8,636 像素，按键后 4.024 秒。 | 同末片，9,314 像素。 |

KITTI 首、中、末截止分别是 `1317042504967930880`、`1317042508071493120`、`1317042510139874304` ns。IntRoLab 分别是 `1415737872926272869`、`1415737880425406933`、`1415737887674568892` ns。KITTI 开页首绘 9.803 秒、末绘 16.954 秒；IntRoLab 5.919 和 10.004 秒。这是几何已在本地的归档回放时间。两轮检测到的外部请求和页面异常均为 0。另对 KITTI 中片首次请求注入断线，Viewer 完整保留末片、末块和游标。解除拦截后，同一历史位置和实时恢复均重新获得像素。[KITTI 像素证据](evidence/kitti0009-viewer.json) · [IntRoLab 像素证据](evidence/outdoorA-viewer.json) · [KITTI 资产失败与重试](evidence/kitti0009-fault.json)

KITTI 用整流 CAM02、Velodyne HDL-64E、同号 OXTS GPS/IMU 位姿。激光投影保留每像素最近光轴 Z。共有时窗来自固定镜像的传感器实际索引，跨传感器同号最大 11.275 ms，缺少逐点时间用于去畸变。数据按 CC BY-NC-SA 3.0 和官方条款登记。E 已复跑 B `d0ad529fd6d8197dbc41f46d19a01d067ea2a016`，三份输入索引逐字节相同。D `6713726fbb082ab544e92b2d177e1016c53b369d` 是两段实际用的固定引擎，几何分别在 E 的私有 CPU 生成。KITTI 复跑副本处理了该 D 版本的会话原点约束。[输入、末块哈希和复跑](HANDOFF.md) · [原错误](evidence/kitti0009-origin-error.txt)

IntRoLab 使用 640×480 双侧 Bayer 相机、左右 CameraInfo 和 TF 标定。深度由有左右一致性筛选的双目视差计算，基线 0.119691661 m。米制位姿来自双目视觉里程计；车轮 TF 提供独立路程核验，留出不更新建图位姿。B 的导入器用 `cfe2ae3b61acff20db0eaf28a1722cb637a76bf9`，官方样例 ZIP 校验为 `051a368f897b3c539f44c7110e1f4856bec9ccbe2fe7b44ec8dafd7f6f8805a5`。官方样例用于本地复跑，原包及派生媒体保存在私有目录。E 使用与 B 正式报告相同的 OpenCV 5.1.0，建图、Rig 和留出索引逐字节一致。旧环境 OpenCV 4.10.0 和 4.13.0 得到不同的派生索引，复跑命令固定用 5.1.0。[B 交接](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/cfe2ae3b61acff20db0eaf28a1722cb637a76bf9/reports/DIY-B/round6/HANDOFF.md) · [B 固定指纹](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/38f209164a8915bd48eae9975c00770b5e985218/reports/DIY-B/round6/logs/outdoorA.json) · [官方发布](https://github.com/introlab/rtabmap_ros/releases/tag/0.23.13) · [输入输出校验和](evidence/field-input-output.sha256)

```bash
# B 源码与 rosbags 0.11.3 需在私有目录准备，A_PACKAGE 为锁定依赖
python3 -m pip install --target "$V/outdoor-python" opencv-python-headless==5.1.0.95
(cd "$V/B-outdoor" && PYTHONPATH="$V/outdoor-python:$V/b-python" python3 -B \
  -m cfsd.sensors.outdoor_stereo --archive "$V/stereo_outdoorA_bag.zip" --output "$V/outdoorA")
PYTHONPATH="$V/D:$PWD" python3 -B -m cfsd.viewer.tests.road_session "$V/outdoorA/rig" "$V/d-outdoorA"
python3 -B -m cfsd.viewer.serve --offline --port 18859 --a-package "$A_PACKAGE" \
  --live-export "$V/d-outdoorA" --b-capture "$V/outdoorA/rig" --final-cutoff-ns 1415737887674568892
# 另开终端，KITTI 用 18858、kitti-0009，并省略 DIY_ROAD_ANCHOR
DIY_ROAD_URL=http://127.0.0.1:18859 DIY_ROAD_CAPTURE="$V/outdoorA" DIY_ROAD_ANCHOR=camera \
  DIY_ROAD_OUT="$V/outdoor-browser.json" node cfsd/viewer/tests/road_replay.cjs
```

## KITTI Odometry 04 已有道路回归

D 独立交付的序列 04 第 0–50 帧首尾跨度 5.207869 秒，左彩色曝光 41 张建图、10 张留出，9 个几何截止。使用同步 Velodyne、P2/Tr 标定、`times.txt` 和 `poses/04.txt`，按 KITTI 条款登记。E 重新从固定镜像运行 `python3 -B -m cfsd.geometry.road_clip "$V/raw" "$V/out"`。输入清单、逐帧导出清单、评测 JSON 和交换 ZIP 均与 D 发布件逐字节一致。旧显示路径实验首、中、末已有实际几何像素。历史跳转等待超过 120 秒，原错误 `page.waitForFunction: Timeout 120000ms exceeded.`。该序列列入已有道路回归。[D 固定交付](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/6713726fbb082ab544e92b2d177e1016c53b369d/reports/DIY-D/round5/road/README.md) · [04 校验](evidence/kitti04-input-output.sha256) · [超时证据](evidence/kitti04-baseline-timeout.json)

第二条道路尚未取得。`curl -sSIL --max-time 15 https://www.nuscenes.org/download` 返回 `curl: (56) CONNECT tunnel failed, response 403`。室外双目已验证 10–30 秒移动机器人记录，KITTI 真实道路仍为 5.155 秒。两段均用于观察回放和绑定，尚未验证动态分离或新视图画质。
