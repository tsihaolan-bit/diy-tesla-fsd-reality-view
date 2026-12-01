# F 组第二轮 CPU 交接

从 F 分支的仓库根运行。准备 Python 3.12 + NumPy、plyfile、Pillow、Node 及首轮同一份 Niantic 独立解码器（见 reports/DIY-F/RESULT.md）。不需要图形设备。下例的 D 是只读检出，F 是当前目录，work 是私有工作目录。

```sh
python cfsd/neural-graphics/round2/verify_scene.py ../D/reports/DIY-D/build ../D/reports/DIY-D/web ../work/spz.mjs ../work/compatibility.json
```

首个跨组输入固定于 D 的 `f7abdefdb0f62c83252b9c1f98ac3263e2da1582`。用 git archive 导出 reports/DIY-D/build 和 reports/DIY-D/web 可保留原始字节。两个索引应描述同一组按截止时间排序的快照。每份 SPZ 的输入哈希、误差、最坏位置的源点索引和轴见 reports/DIY-F/round2/d1-readback.json。返回码 0 表示所有快照通过，单个快照失败会记录原因并继续。当前支持 D 的单时刻、原数量、各向同性、SH0 初始化；普通 XYZ/RGB PLY 仅用作几何和颜色见证。

## 直接复跑已发布的 30 秒输出

从 F 仓库根运行。下例的 D 为 `82a03ae22b8dcaff94b27e5fd80be695339f0a5c`。在 Windows 导出固定版本请用 `git -c core.autocrlf=false archive --output=... <SHA> -- <目录>` 并解包，使文本哈希也与 Git 原始字节一致。原版几何和解码库均在输入目录中只读使用。

```sh
S=cfsd/neural-graphics/round2
D=../D/reports/DIY-D/round2/common-full
W=../work
python "$S/verify_scene.py" "$D/build" "$D/web" "$W/spz.mjs" "$W/full.json"
python "$S/checks.py" "$D/build" "$D/web" "$W/spz.mjs"
python "$S/projection.py" "$D/build" "$D/web" "$W/plan" --wasm "$W/spz.mjs"
python "$S/plancheck.py" "$W/plan/s00125-follow" "$D/web"
```

projection.py 使用**新的输出目录**，添加 `--capture <B 完整采集目录>` 可核查独立的 B/D 已知点。checks.py 仅在临时副本修改数据，TMPDIR 可指向已有的私有 CPU 工作目录。投影使用右手局部 FLU、相机 RDF、米、半整数像素中心，图像左上边界为 (0,0)。D 的已发布目标相机和 DIY 跟随/侧向/俯视预设分别保存。已知点对准容差为 0.000001 像素；PNG 中空白区域表示缺少参考颜色。

完整包中的 trajectory.json 包含所有采样槽的相机矩阵；每个 shot.json 给出实验抽样、静止重复、观测截止和重置边界。每个镜头冻结一个快照，跟随段采用截止时刻之前最多三个实际姿态及一次末姿态停留；切换俯视或侧视用新进程开始，避免混入前镜头时序历史。各组不同时刻的输出不得拼成实时传感器流。CPU 生成的单像素最近点投影可做轴向/标定参照，不复现透明高斯的体积分。

plancheck 默认逐项检查已生成的场景/相机/配置哈希并打印两个 argv 与工作目录。计划里的独显索引是待核实的 0。给定 `--viewer <exe>` 时校验文件存在。后续获准上机才按输出在各自工作目录执行，限制每个进程 60 s；保存实际进程退出码为 exit.json 的 returncode、原始 viewer.log 与图像，另行核对适配器、输入输出尺寸及 P95 的逐帧来源。用 `--results` 拒绝回退、未执行的 RR、缺帧图、错误尺寸或缺失引导图。通过文件检查后仍需人工确认画面和显卡。内参读取与 vkgs 实际默认视场见首轮报告。

## 重建同一份输入

私有环境使用 NumPy 2.3.5、Pillow 13.0.0、plyfile 1.1.3、Node 24.14.0。B 固定在 `23bee7a80ff6e35a035eb8e0d43dc34d2b79660e`，E 固定在 `1002e349ba8542d72f91c9d871a3137b6720bd84`。下面是 POSIX shell 写法，各子进程使用同一个私有 Python。Windows 的多项 PYTHONPATH 用分号。Niantic 模块按首轮命令取固定版本，哈希在代码中校验。

```sh
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export PYTHONPATH="../B:../D:../E"
python -m cfsd.sensors.capture_sequence --variant full --seed 42002 --output "$W/generated"
python "$S/canonical_capture.py" "$W/generated" "$W/full" 1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad
python -m cfsd.sensors build --manifest "$W/full/capture.json" --calibration "$W/full/calibration.json" --output "$W/rig"
python -m cfsd.geometry build "$W/rig/observations.json" "$W/build" --front-camera front --require-sync --key-every 100 --voxel .12 --conservative
python -m cfsd.geometry export "$W/build" "$W/web"
python "$S/compare_rebuild.py" "$D/web" "$W/web" "$W/rebuilt.json"
python -m cfsd.viewer.serve --d-export "$D" --b-capture "$W/rig" --inspect > "$W/e.json"
python "$S/compare_catalog.py" "$W/e.json" "$D/build" "$W/full" "$W/e-join.json"
python "$S/projection.py" "$D/build" "$D/web" "$W/plan-with-point" --capture "$W/full" --wasm "$W/spz.mjs"
```

canonical_capture.py 只复制到新目录，JSON 统一 LF 后重新计算每个文件的 SHA256，并要求整份清单与公布值完全相符。不同系统生成的 gzip OS 字节可能不同，compare_rebuild.py 同时报容器及解压后的 SHA256。公开图均为程序合成的几何检查材料。代码沿用 DIY 的 Apache-2.0 和仓库 NOTICE；Niantic SPZ/WASM 遵 MIT，NumPy 遵其 BSD 条款，Pillow 采用 HPND，plyfile 遵 GPL-3.0-or-later，以上依赖均外部提供。
