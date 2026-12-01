# DIY-E-002 · 离线回放交接入口

A 可直接启动或检查 B/D 的本地输出。启动只读取 bundle 与旁路，返回原版 Spark/Three.js 扩展界面。固定本地 JavaScript 版本为 `three@0.180.0` 和 `@sparkjsdev/spark@2.4.0`。`--offline` 在启动前拒绝缺失依赖，并限制页面资源为本机。

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m cfsd.viewer.serve \
  --d-export "$D_OUTPUT" --b-capture "$B_RIG" --deps "$LOCAL_NODE_MODULES" \
  --offline --inspect > normalized.json
PYTHONDONTWRITEBYTECODE=1 python3 -m cfsd.viewer.serve \
  --d-export "$D_OUTPUT" --b-capture "$B_RIG" --deps "$LOCAL_NODE_MODULES" \
  --offline --port 8790
```

`D_OUTPUT` 包含 `build/` 和 `web/`，`B_RIG` 包含 `snapshot.json` 和 `rig.json`。也可在这两个目录的共同上级使用 `--library /path/replay.json`。此方式与直接入口读取同一套事实。

```json
{
  "schema_version": "2.0",
  "recording": {"d_export": "d-output", "b_capture": "b-rig"}
}
```

原版启动仍可用 `--bundle "$A_WEB/synth"`。独立 D 导出可省略 `--b-capture`。`--inspect` 和 HTTP `/library.json` 输出相同的场景、坐标、每快照原片及钟域。页面侧读接口为 `window.diyObserver.inspect()`。缺前相机时，界面明确提示缺失，只列该快照真实可用的相机。若输入是 P6 PPM，服务只生成显示用无损 PNG，原文件字节保留。

快测可用 B 的首轮 `reports/DIY-B/diy-b-sample.zip`，提交 `53a8dea4ff63d9538ea22c1a03e803792a5731b9`，ZIP SHA-256 `12f28c9716b6325eb216a2098dd0392e5dafe674bebcf61c732d0d62c71ca92f`；D 第二轮先行包位于 `reports/DIY-D/round2/first`，提交 `fe009b733f6b567a82f1f79cf323beb5af76039b`。预期第 0、2 帧只有左原片，源世界原点为 `[1012.5,-75,2]`。

A 的 `cfsd.repro.offline prepare` 输出可简化依赖交接。把 `--deps` 换成 `--a-package "$A_PACKAGE"`，E 启动前校验 A 的固定 vendor 锁和实际文件 SHA-256。A 调用回放时可以用 `--inspect` 取得标准化数据来做黑盒断言。

D 的整段输出和 C 的实际可选结果可用同一个回放入口。
```bash
python3 -m cfsd.viewer.serve --d-export "$D_COMMON_FULL" --b-capture "$B_FULL_RIG" \
  --c-results "$C_COMMON_FULL" --a-package "$A_PACKAGE" --offline --port 8790
```
v2.0 JSON 可在 `recording` 中追加相对路径 `c_results`。启动会校验 C 绑定的 D 文件哈希。勾选 AI 后对照同一固定视角的 D 原几何和 C 分类变更。右侧「导出会话」生成 JSON，包含阶段计时、快照、来源、坐标、断连与丢弃记录。B v1.0 视频序列支持以显示媒体 PTS 查找同一个掩码帧。
