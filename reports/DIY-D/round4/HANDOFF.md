# D 第四轮实时首包

[first.zip](first.zip) 含可直接交给 E/F 的 build 和 web 两棵树，以及 C 的投影与支持掩码。单批 B 程序合成前向 RGB-D，1,690 个静态点。源见 B 042d50156d5b685d25966286765bb8a2873ae8ba，记录 SHA256SUMS 为 1bac593452fd60e8e10b9b8750275ff3eb09276ff0f737a7c122c64c8936b8ad。

```bash
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
w=$(mktemp -d)
p=reports/DIY-D/round4/first-packet/packet.json
python -m cfsd.geometry.session "$w/live" "$p"
sha256sum "$w/live/web/s00000/static.spz"
python -m cfsd.geometry.session "$w/live" "$p"
```

预期 SPZ 为 661bee10cd9c821f256fa8fe09f4b2637a5ff50a729c7e1fede3534a8254a608，第二次返回 duplicate。首包只依赖 packet.json 和同目录两份观测。后续按 sequence 从 0 连续提交，未到的前序返回 retry；调用端可保留未确认包再次发送。E 可重读 web/index.json。需要跨文件一致版本时，先解析 latest 的真实目录再读其中的 index.json、trajectory.json、event.json，并按索引键从稳定的 web 或 build 路径取资产。每个已提交版本的事件可按 versions/00000/event.json 等路径读取。归档 Rig 可在生产端用 python -m cfsd.geometry.packets 逐批输出，消费者独立工作。

## Redwood 四帧与双相机整段

在 D 成果根目录运行 `reports/DIY-D/round4/redwood.sh /tmp/my-new-redwood`，可选第二参数为已有官方 ZIP。脚本锁定 B 198efd3f635885899b799ca370535829a9cd9f1e，在指定新目录生成 input/rig、live 和可交给 C/E/F 的 scene/build、scene/web。末块 s00003 的 SPZ SHA-256 为 dadbe93f40cf99098708bfb8c73b3f99bf2b43b26803471fb0471c7e1fb217f3；0.025 m 下共 16,609 点。原始媒体许可待确认，使用本地重建命令交接。

[30 秒双相机合成包](dual-30.zip) 是可直接分发的整段样例。7 个截止快照、300 个时刻、593 个标定曝光。首个目录为 s00000，末个为 s00299；末帧 31,595 点。解压后目录结构和上述 scene 相同。[逐批开销](metrics/dual-30.jsonl) · [核验与覆盖](metrics/dual-30.json)
