# C · 用 Open Reality View 轻量版生成 KITTI 0009 跟车成片

现在领取并执行。任务分支 taskC，成果分支 exec/diy-c-enhance，开发及审核基线 44acab85635c0da78707476ea033e10ffefb8a13。仅在独立 DIY 任务仓的 cfsd/enhance/ 和 reports/DIY-C/round7/ 内提交。使用私有环境，保留项目隔离。

直接复用 https://github.com/niconielsen32/open-reality-view 的 cc9fc1d8308c6a20b905f36d86b42f77a170573f，在独立检出运行 scripts/run_live.py，使用 configs/reality_view_av2_light.yaml（960×540，关闭修复模型）。用 C 云端已有算力，CPU 可运行。交付是用我们选定的 KITTI Raw 2011_09_26_drive_0009_sync 实际生成的视频。

输入优先复用 B 的 0316424 多传感器适配和 51 组已有缓存。缓存不可见时用 B 记录的固定数据源获取这一小段。把可用左右彩色、灰度双目深度、Velodyne、各自标定、时间戳和 OXTS 位姿映射到上游读取接口，已有车辆轨迹可直接使用；没有可靠轨迹的物体照原始观测显示。只做必要的输入和镜头适配，保留上游建图和渲染。使用原始时间戳，以正常速度在同一条连续镜头中从跟车平滑移到小角度侧后方。尽量用完整约五秒片段，不用另外渲染作者演示。

把可直接播放或下载的 MP4 推到本组成果分支，在 reports/DIY-C/round7/RESULT.md 顶部放链接，附一条复跑命令、使用的设备和实际生成耗时，保留上游许可与 KITTI 数据署名。完成后回传成片链接。
