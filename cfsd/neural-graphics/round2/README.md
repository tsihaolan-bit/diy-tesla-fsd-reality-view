# F 组第二轮 CPU 交接

从 F 分支的仓库根运行。准备 Python 3.12 + NumPy、plyfile、Pillow、Node 及首轮同一份 Niantic 独立解码器（见 reports/DIY-F/RESULT.md）。不需要图形设备。下例的 D 是只读检出，F 是当前目录，work 是私有工作目录。

```sh
python cfsd/neural-graphics/round2/verify_scene.py ../D/reports/DIY-D/build ../D/reports/DIY-D/web ../work/spz.mjs ../work/compatibility.json
```

首个跨组输入固定于 D 的 `f7abdefdb0f62c83252b9c1f98ac3263e2da1582`。用 git archive 导出 reports/DIY-D/build 和 reports/DIY-D/web 可保留原始字节。两个索引应描述同一组按截止时间排序的快照。每份 SPZ 的输入哈希、误差、最坏位置的源点索引和轴见 reports/DIY-F/round2/d1-readback.json。返回码 0 表示所有快照通过，单个快照失败会记录原因并继续。当前支持 D 的单时刻、原数量、各向同性、SH0 初始化；普通 XYZ/RGB PLY 仅用作几何和颜色见证。
