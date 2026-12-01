"""Generate a local HTML comparison using only sibling assets; no server or online dependencies."""

import argparse
from html import escape
from pathlib import Path
from shutil import copyfile

from .frames import asset, read_json, write_json


def page(root, title, panels):
    control = []
    for p in panels:
        opts = "".join(
            f'<option value="{escape(path, quote=True)}">{escape(label)}</option>'
            for label, path in p["layers"].items()
        )
        first = next(iter(p["layers"].values()))
        for path in p["layers"].values():
            if not asset(root, path).is_file():
                raise ValueError(f"missing comparison layer {path}")
        control.append(
            f"<section><h2>{escape(p['name'])}</h2><p>{escape(p['source'])}</p>"
            f"<label>图层 <select>{opts}</select></label>"
            f'<img src="{escape(first, quote=True)}" alt="{escape(p["name"])}"></section>'
        )
    html = """<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<style>body{margin:2rem;background:#131a21;color:#ecf4f7;font:16px Inter,sans-serif}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:1.5rem}section{background:#1e2934;padding:1rem}h1{font-size:1.6rem}h2{font-size:1.15rem}p{color:#bfd0d8}select{padding:.4em}img{display:block;width:100%;margin-top:1rem;image-rendering:pixelated}label{color:#d3e5eb}</style>"""
    html += (
        f"<title>{escape(title)}</title><h1>{escape(title)}</h1><main>"
        + "".join(control)
        + "</main>"
    )
    html += """<script>for(const s of document.querySelectorAll("select"))s.addEventListener("change",()=>s.closest("section").querySelector("img").src=s.value)</script></html>"""
    (root / "index.html").write_text(html, encoding="utf-8")
    write_json(
        root / "layers.json",
        dict(title=title, panels=panels, enhancement_default="off"),
    )


def generate(work, output):
    output.mkdir(parents=True, exist_ok=False)
    pairs = read_json(work / "paired/pairs.json")["rows"]
    panels = []
    for slot in (125, 200):
        row = next(
            r
            for r in pairs
            if r["slot"] == slot and r["voxel_m"] == 0.12 and r["view"] == "side"
        )
        for mode in ("front", "dual"):
            key = f"{slot}-{mode}"
            dest = output / key
            dest.mkdir()
            folder = work / "paired" / f"0.12-{key}"
            files = {
                "基础几何": "geometry.png",
                "独立评测相机": "reference.png",
                "观测支持": "support.png",
                "未知": "unknown.png",
                "再次显露": "revealed.png",
                "动态残影候选": "ghost.png",
            }
            for cam in ("front", "left"):
                name = f"source-{cam}.png"
                if (folder / name).is_file():
                    files[f"来源原片 · {cam}"] = name
            for f in files.values():
                copyfile(folder / f, dest / f)
            index = read_json(work / f"{mode}-mock/index.json")
            mock = next(
                r
                for r in index["views"]
                if r["snapshot_id"] == row["source"][mode]["snapshot"]
                and r["view_type"] == "side"
            )
            path = asset(work / f"{mode}-mock", mock["view"])
            cv = read_json(path)
            if cv["enhanced_rgb"]:
                copyfile(asset(path.parent, cv["enhanced_rgb"]), dest / "mock.png")
                files["CPU mock（可选）"] = "mock.png"
            for kind, label in (
                ("ai_repair", "修复掩码"),
                ("ai_completion", "补全掩码"),
            ):
                name = cv["pixel_masks"][kind]
                copyfile(asset(path.parent, name), dest / name)
                files[label] = name
            name = "前＋左" if mode == "dual" else "仅前视"
            source = row["source"][mode]
            panels.append(
                dict(
                    name=f"槽 {slot} · {name}",
                    source=f"合成路线 · 侧向评测相机 · 几何年龄 {source['age_ms']:g} ms",
                    cutoff_ns=row["cutoff_ns"],
                    snapshot=source["snapshot"],
                    layers={k: f"{key}/{v}" for k, v in files.items()},
                )
            )
    page(output, "单前视与双相机的同视角对照", panels)


def private_pages(work):
    for folder, title, base in (
        (
            "indoor-final",
            "Redwood 室内留出观测",
            {
                "基础几何": "geometry.png",
                "建图原片 00003": "mapping.png",
                "留出原片 00004": "reference.png",
            },
        ),
        (
            "road-score",
            "Argoverse 2 道路稀疏 LiDAR",
            {
                "首扫预测反射强度": "prediction-intensity.png",
                "留出扫描反射强度": "holdout-intensity.png",
            },
        ),
    ):
        dest = work / folder
        files = base | {
            "支持": "support.png",
            "未知": "unknown.png",
            "有效参考": "valid_reference.png",
            "可见表面一致": "agreement.png",
            "后方遮挡": "occluded.png",
            "前方冲突": "foreground_conflict.png",
            "深度边缘": "edge.png",
        }
        label = (
            "实际道路 · 激光反射强度 · 无同步 RGB"
            if folder == "road-score"
            else "Augmented ICL-NUIM 渲染室内样例 · 配准 RGB-D · 里程计位姿"
        )
        page(dest, title, [dict(name=title, source=label, layers=files)])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    generate(a.work, a.output)
    private_pages(a.work)
