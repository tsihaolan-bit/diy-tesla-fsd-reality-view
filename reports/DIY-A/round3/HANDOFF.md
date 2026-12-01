# Agent A 第三轮 · 可复跑计时交接

首份结果使用第二轮 30 秒程序合成录制，B 规范化、D 建图与导出、E 浏览器完成首帧和切侧视。D 首个可用中间快照从建图子进程启动计 506.344 ms。E 从导航到有效帧 4979.171 ms，从侧视按下到新视角完成绘制 1112.011 ms。离线开始到 E 有效帧 25426.191 ms。首份验收运行时 A 工具尚在工作树中，后续矩阵会给出干净提交。数据不是正式 Isaac。 [首份计时 JSON](first/benchmark.json) · [CSV](first/timings.csv) · [场景索引](first/index.json)

准备 venv，执行当前成果分支中的命令。第二轮输入可直接复用，也可从发布的 B 检出重新生成。保留私有目录，`--fetch` 只在计时前取指定的正式 Git SHA，断网复跑可省略并复用私有对象库。A 的本地 JavaScript 由第二轮离线入口生成，并在计时开始前校验。

```bash
DIY_RUN=$(mktemp -d)
python3 -m venv "$DIY_RUN/venv"
DIY_PY="$DIY_RUN/venv/bin/python"
"$DIY_PY" -m pip install --no-cache-dir -r cfsd/repro/requirements-cpu.txt -r cfsd/repro/requirements-browser.txt
# 按固定 B SHA 在独立只读检出的根目录生成，不生成真值。
DIY_RUN=$(realpath "$DIY_RUN")
(cd "$B_CHECKOUT" && OPENBLAS_NUM_THREADS=1 "$DIY_PY" -B -m cfsd.sensors.capture_sequence \
  --variant full --seed 42002 --output "$DIY_RUN/recording")
(cd "$DIY_RUN/recording" && sha256sum -c SHA256SUMS --status && sha256sum SHA256SUMS)
OPENBLAS_NUM_THREADS=1 "$DIY_PY" -B -m cfsd.repro.offline prepare --profile small --root "$DIY_RUN/a-package"
"$DIY_PY" -B -m cfsd.repro.e2e --recording "$DIY_RUN/recording" --root "$DIY_RUN/first" \
  --a-package "$DIY_RUN/a-package" --git-store "$DIY_RUN/peers.git" --fetch \
  --b-sha 22defd75b53ae9251b6a07d4a6e7f05f394b2a16 \
  --d-sha dd92ce677cd34edb308c7ed59e9aa8e134f2f8a2 \
  --e-sha 01674670aa52625bf58da309f7fecfa039cd1bb2 \
  --durations 30 --repeats 1
```

`benchmark.json` 与 `timings.csv` 每次运行完成即更新。每次的 `result.json`、CLI 日志和 `d/web/index.json` 另存。跑完整矩阵时改用新根目录，并传 `--durations 5 30 --repeats 3`。每档以同一源起点截取真实曝光，保留两档各自的输入规模和哈希。不会把前缀媒体重采样成同一个数量。

工具读取 B 已规范化前的只读观测目录或其 ZIP。正式 Isaac 必须使用负责人授权的原录包并经 B 转成 `capture.json`、`calibration.json` 及引用的观测资源，再由 A 按同一命令计时。原生 ROS 2 bag 转换归 B。只有一条相机流时通过 `--front-camera <id> --admission diagnostic` 选择单相机诊断兼容路径。此处没有正式 Isaac 运行结果。
