# Agent A 第二轮 · 可复跑输入

原版小场景的固定输入是程序合成街道，种子 1、scale 0.3、12 帧、12 Hz。提供未降采样的原版导出与轻量显示两档。可先用这个包验证浏览器和历史轨迹。保存运行目录的 `package_manifest.json`，其中记录逐文件 SHA-256、原始静态 SPZ 的 SHA-256 和轻量显示档信息。

在成果分支 checkout 根目录运行。

```bash
DIY_RUN=$(mktemp -d)
python3 -m venv "$DIY_RUN/venv"
DIY_PY="$DIY_RUN/venv/bin/python"
"$DIY_PY" -m pip install --no-cache-dir -r cfsd/repro/requirements-cpu.txt
OPENBLAS_NUM_THREADS=1 "$DIY_PY" -B -m cfsd.repro.offline prepare --profile small --root "$DIY_RUN/demo"
"$DIY_PY" -B -m cfsd.repro.offline verify --root "$DIY_RUN/demo"
"$DIY_PY" -B -m cfsd.repro.offline replay --root "$DIY_RUN/demo" --port 8817
```

准备需要访问锁定的 jsDelivr 模块和 MIT 许可。完成后可断网打开 `http://127.0.0.1:8817/`。复制整个 demo 目录便可移动到另一台机器。用 `--profile original` 和另一个根目录生成原版 60 帧配置。E 可消费 `demo/web/synth`，D/F 可从 `demo/source/bundle` 读取原始合成输入。轻量播放数据在 `demo/web/synth-lite`。回放用的 HTML 只在运行目录将上游 CDN 地址替换为本机地址，项目内的原版 viewer 保持不变。默认使用原版几何车。

若缺文件，`verify` 给出相对路径，`replay` 退出。用同一 profile 和 root 重新运行 `prepare`，有效依赖和生成阶段会复用。已持有第一轮验签缓存时可给 `prepare` 加 `--seed-cache <dir>` 供校验恢复。脚本内依赖锁列出来源版本及内容哈希。 [依赖锁](../../../cfsd/repro/browser-lock.json)

## B→D→E 传感器回放

先准备原版包以取得经过核验的 JavaScript 依赖，然后运行 B、D、E 的固定版本 CLI。使用 `--variant short` 获得同源 3 秒回归输入，`--variant full` 为 30 秒正式输入。支持断网验证和离线启动。首次 prepare 会按锁下载三个提交的 Git 对象（已有时复用）。E 的 `--a-package` 会重新核对 A 的固定依赖锁和文件哈希。`--local-only` 可检查已缓存的前提。真值目录不会生成或传入重建。

```bash
"$DIY_PY" -B -m cfsd.repro.sensor_replay prepare --variant full \
  --root "$DIY_RUN/sensors" --demo-root "$DIY_RUN/demo"
"$DIY_PY" -B -m cfsd.repro.sensor_replay verify --root "$DIY_RUN/sensors"
"$DIY_PY" -B -m cfsd.repro.sensor_replay replay --root "$DIY_RUN/sensors" --port 8819
```

打开 `http://127.0.0.1:8819/`。`sensors/sensor_result.json` 包含 A/B/D/E 的执行身份、共同录制哈希、命令、D 快照和归一化 E 目录。`sensors/capture`、`sensors/rig`、`sensors/d` 分别是完整 B 输入、B 规范化输出和 D 几何/回放产物。浏览器探针需额外安装 `requirements-browser.txt`，并使用系统 Chromium。 [跨组锁](../../../cfsd/repro/sensor-lock.json)

```bash
"$DIY_PY" -m pip install --no-cache-dir -r cfsd/repro/requirements-browser.txt
"$DIY_PY" -B -m cfsd.repro.sensor_browser --root "$DIY_RUN/sensors" \
  --origin http://127.0.0.1:8819 --out "$DIY_RUN/sensor-check"
```
