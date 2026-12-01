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
