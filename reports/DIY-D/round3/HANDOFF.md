# D 首块（第二轮程序合成路线）

A/E/F 可直接读 [web/index.json](first/web/index.json)、[时间事件](first/events.jsonl) 和 [米制几何索引](first/build/index.json)。事件 first_chunk_ready 在实际 SPZ 解码、原片检查和索引发布后发出；消费 JSONL 每行一条。首块 front-0000 为 1,690 点，SPZ SHA-256 为 661bee10cd9c821f256fa8fe09f4b2637a5ff50a729c7e1fede3534a8254a608。

在本提交仓库根目录执行（Python、NumPy、Pillow），使用全新输出目录。小输入仅含一帧已注册的前视 RGB-D 与其标定、位姿、虚拟视点。父记录 SHA256SUMS 为 1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad，规范化由 B 042d50156d5b685d25966286765bb8a2873ae8ba 完成。首发时间来自完整 293 次前视曝光索引的第一帧。独立摘取第一帧复跑所得 web 目录逐字节相同。

```bash
run=$(mktemp -d)
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
python -m cfsd.geometry.stream reports/DIY-D/round3/first-input/observations.json "$run/first" --first-only
sha256sum "$run/first/web/s00000/static.spz"
cmp reports/DIY-D/round3/first/web/s00000/static.spz "$run/first/web/s00000/static.spz"
```

## 30 秒整段交接

[full.zip](full.zip) 打包 build/、web/、全部 293 张前视原片与轨迹、7 个几何截止和计时事件。首发之后的版本另存完整轨迹原片并传递 B 标注的采集类别。A 可直接取 [5 秒](events-5.jsonl) 和 [30 秒](events-30.jsonl) 两组 JSONL 计时；first_chunk_ready 表示可读取文件的墙钟时刻，浏览器首绘由 E 单独计时。

```bash
r=$(realpath reports/DIY-D/round3)
run=$(mktemp -d)
unzip -q "$r/full.zip" -d "$run/scene"
(cd "$run/scene" && sha256sum --check --status "$r/full-files.sha256")
python -m cfsd.geometry replay "$run/scene/web" --at-ns 1800000028900000123
```

E 的 --d-export 可指向解压得到的 scene/。将 --b-capture 指向同一份规范化 B 录制目录，可取 593 张双相机原片；D 自身的重建只使用前向 293 帧。F 的 verify_scene.py 消费 scene/build 与 scene/web。[E 读回](e-readback.json) · [F 解码](f-readback.json)

## B 第三轮转换器交付后的单前视包

推荐接入 [solo30.zip](solo30.zip)，同路线的 [solo5.zip](solo5.zip) 供快速验证。二者只含 front。包内 build/ 与 web/ 是同一组截止的 D/F 与 E 入口。B 35ec2f605d2ca24ec50f1bf135a9f81bd6f6386a 在建图前分离了 left。A 可取 [单路 5 秒事件](solo5-events.jsonl) 与 [单路 30 秒事件](solo30-events.jsonl)。协议回归 [ros-d.zip](ros-d.zip) 使用程序写入的四帧 ROS 2 SQLite bag，传感器时间跨 0.3 秒。

```bash
r=$(realpath reports/DIY-D/round3)
run=$(mktemp -d)
unzip -q "$r/solo30.zip" -d "$run/scene"
(cd "$run/scene" && sha256sum -c "$r/solo30.sha256" --status)
python -m cfsd.geometry replay "$run/scene/web" --at-ns 1800000028900000123
```
