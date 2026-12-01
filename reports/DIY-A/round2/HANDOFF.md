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
