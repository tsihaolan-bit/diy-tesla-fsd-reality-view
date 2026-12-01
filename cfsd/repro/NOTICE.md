# 复现与演示所用材料

本模块以固定提交 `f85a15bfb09632c1699358f60fde584cc8795bbe` 的原版合成器、导出器和 viewer 运行。FaceNinja 代码与内置程序车模受项目 Apache-2.0 条款约束。保留仓库原版 LICENSE、NOTICE 和 LICENSES.md；静态构建目录也复制 LICENSE 与 NOTICE。 [原版 NOTICE](../../NOTICE) · [原版许可清单](../../LICENSES.md)

| 项目 | 用途及来源 |
| --- | --- |
| 合成街道、动态车点和前视图 | 原版 `tests/web3d_synth.py`，固定种子 1，程序生成 |
| 默认自车 | 原版 `viewer/viewer3d.html:buildCar` 程序化几何 |
| 原版自车 GLB | 基线仓库的 `assets/car.glb`，署名 RBLXSupercars，许可未核实，仅私有回环对照。该文件和对照截屏均不随本次成果发布 |
| three.js r180 / Spark 2.4.0 | 原版 jsDelivr import map 指定资源，MIT；验签测试缓存位于私有目录 |
| NumPy 2.3.5 / OpenCV 4.13.0.92 / Pillow 13.0.0 | CPU 生成与验证环境，BSD-3-Clause / Apache-2.0（OpenCV）/ HPND（Pillow），不随静态输出打包 |
| Playwright 1.62.0 / Chromium 156 | 仅浏览器验证。Playwright Apache-2.0，Chromium BSD 风格主许可证及第三方组件许可 |
| Phase 1 数据与模型 | AV2 Sensor CC BY-NC-SA 4.0，Depth Pro 2 模型为 Apple 研究许可，Ultralytics/YOLO11x-seg 依上游许可。Difix / SD-Turbo 受 NVIDIA 与 Stability AI 条款约束。本轮均未获取 |

“Tesla”和“FSD”用于引用上游作品名称。项目与 Tesla 无合作或背书关系。 [three.js 许可](https://github.com/mrdoob/three.js/blob/r180/LICENSE) · [Spark 许可](https://github.com/sparkjsdev/spark/blob/main/LICENSE)
