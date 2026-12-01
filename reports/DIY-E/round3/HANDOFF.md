# DIY-P0-E-003 · 第一批同步回放交接

供 A 接入端到端测试。当前可复跑输入为 B 第二轮程序合成记录，含 300 个回放时刻、593 张原片和 D 的 6 个独立截止几何。真实 Isaac 录包待交接。

## 启动

把 B、D、A 的固定提交检出到私有目录。E 从自己的成果分支直接启动。

| 来源 | 固定提交 | 产物 |
| --- | --- | --- |
| B | `042d50156d5b685d25966286765bb8a2873ae8ba` | `full-admitted`，同批采集清单 SHA-256 `1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad` |
| D | `82a03ae22b8dcaff94b27e5fd80be695339f0a5c` | `reports/DIY-D/round2/common-full`，`web/index.json` SHA-256 `fe544283f27ee38e4f091393d1de2777edf60649100242cf240872b75d97f6fc` |
| A | `a89dbb8a4675a2e67865d19be232d70e0986a976` | 小型离线包 vendor 锁 `8370fe740ee2b508b0c87a0031e1417f0a343c05c8dfcd7abe5295cea497cdf1` |

```bash
export R=/workspace/scratch/diy-e-r2
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=
(cd "$R/ref-B" &&
  python3 -m cfsd.sensors.capture_sequence --variant full --seed 42002 --output "$R/full" &&
  python3 -m cfsd.sensors build-recording --manifest "$R/full/capture.json" \
    --calibration "$R/full/calibration.json" --output "$R/full-admitted" &&
  python3 -m cfsd.sensors validate-recording --data "$R/full-admitted")
(cd "$R/full" && sha256sum -c SHA256SUMS --status && sha256sum SHA256SUMS)
(cd "$R/ref-A" && python3 -B -m cfsd.repro.offline prepare --profile small --root "$R/a-demo")
(cd "$R/ref-A" && python3 -B -m cfsd.repro.offline verify --root "$R/a-demo")
python3 -B -m cfsd.viewer.serve --offline --port 18775 \
  --b-capture "$R/full-admitted" \
  --d-export "$R/ref-D/reports/DIY-D/round2/common-full" \
  --a-package "$R/a-demo"
```

已有锁定的 A 包和规范化 B 目录时直接执行最后一条命令。也可用 `--deps /private/node_modules` 代替 A 的包，版本 Three.js 0.180.0、Spark 2.4.0。打开 `http://127.0.0.1:18775/sync?dpr=.35`。拖到第 125 槽可见前相机缺帧，手动选择左相机可看当槽真实来源的合成曝光。第 126 槽沿用第 125 槽几何，几何年龄应为 100,000,000 ns。侧视是生成几何视角，原片相机独立选择。

## A 可调用的浏览器接口

- `window.diySyncReplay.inspect()` 读当前截止、原片 ID 与曝光、几何 ID 和截止、离线状态及整段验收进度。
- `window.diySyncReplay.events()` 读已发生的事件，也可用 `diy:geometry_first_paint`、`diy:view_switch_drawn`、`diy:sequence_interaction_ready` 监听对应的页面事件。
- `await window.diySyncReplay.verifySequence()` 在本地顺序绘制几何，分批请求与解码原片，完成跟随到侧视的像素验证。等待返回 `ready: true` 或记录缺项。这个过程会暂时改变可见帧和视角，完成后恢复调用前的选择。
- `geometry_first_paint` 只在当前可见的 iframe 中读取到 Spark 对 RGB 的贡献后发出。包含绘制确认浏览器时间 `elapsed_ms`、选择时间 `selected_elapsed_ms`、录包曝光 `captured_at_ns`、回放截止 `cutoff_ns` 及几何的 `geometry_cutoff_ns`。
- `view_switch_drawn` 表示同一几何在跟随与侧视下均有可见像素，且相机眼点改变。 `sequence_interaction_ready` 要求全数原片可解码、各关键几何均有像素且完成一次有效切视角。各次浏览器运行从导航独立计时，录包时钟另列。

首轮冒烟记录在 SwiftShader 上确认第 0 槽跟随 2,991 像素、侧视 3,692 像素发生变化，完整序列的测量继续追加。

## D 第三轮发布包

D 的 `ebb94d5e79329c910cc65648a30dcd8efd1c0d37` 提供 `reports/DIY-D/round3/first` 和单前相机的 `first-input`。D 的 `4ad0eb2d528f57125785a9fcdfec70d8d25d2090` 提供同一路线的 [整段包](https://github.com/tsihaolan-bit/diy-tesla-fsd-reality-view/blob/4ad0eb2d528f57125785a9fcdfec70d8d25d2090/reports/DIY-D/round3/HANDOFF.md)，解压后用作 `--d-export`，B 的 `full-admitted` 仍用作 `--b-capture`。首截止直接显示 `front-0000`，`left-0000` 晚 7 ms，仅在下一组截止时可选。
