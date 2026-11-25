#!/usr/bin/env python3
"""Browser-viewer mesh dump -> the .npz the live server and tools/render_share.py read (rv/carmesh.py).

  python tools/mesh_extract/to_npz.py car     car_extract.out     car_mesh.npz
  python tools/mesh_extract/to_npz.py traffic traffic_extract.out traffic_mesh.npz

The dump comes from the viewer itself, so the GPU meshes match what the browser draws (scale, axes, paint, glass):
serve out/all (python3 scripts/serve.py), then

  GPU=1 node tools/mesh_extract/cdp.mjs "http://127.0.0.1:8799/viewer3d.html?d=web3d/<scene>&t=8&play=0" \
      "$(cat tools/mesh_extract/car_steps.json)" --w 640 --h 360 > car_extract.out

(traffic_steps.json the same way). cdp.mjs drives headless Chrome (/usr/bin/google-chrome) over the DevTools protocol;
the last step's "eval" prints one line "eval: <JSON string>" holding base64 arrays: P positions, N normals, C colours,
M material flags (paint / glass / ...), I triangles, and per traffic type K paint mask.
"""
import base64
import json
import sys

import numpy as np


def load(path):
    """the JSON object from a cdp.mjs output (the 'eval: ' line) or a file holding just that JSON string"""
    txt = open(path).read()
    lines = [ln[6:] for ln in txt.splitlines() if ln.startswith("eval: ")]
    s = json.loads(lines[-1] if lines else txt)
    return json.loads(s) if isinstance(s, str) else s


def arrays(v, traffic):
    b = lambda k, t: np.frombuffer(base64.b64decode(v[k]), t)
    out = {"P": b("P", np.float32).reshape(-1, 3), "N": b("N", np.float32).reshape(-1, 3),
           "C": b("C", np.uint8).reshape(-1, 3), "M": b("M", np.uint8).reshape(-1, 4),
           "I": b("I", np.uint32).reshape(-1, 3).astype(np.int32)}
    if traffic:
        out["K"] = b("K", np.uint8)
    return out


def main():
    kind, src, dst = sys.argv[1:4]
    d = load(src)
    if kind == "car":
        out = arrays(d, False)
        P = out["P"]
        print("car", P.shape[0], "verts", out["I"].shape[0], "tris, bbox", P.min(0).round(2), P.max(0).round(2))
    elif kind == "traffic":
        out = {}
        for ty, v in d.items():
            for k, a in arrays(v, True).items():
                out[f"{ty}_{k}"] = a
            print(ty, out[f"{ty}_P"].shape[0], "verts", out[f"{ty}_I"].shape[0], "tris")
    else:
        sys.exit("kind must be car or traffic")
    np.savez(dst, **out)
    print("->", dst)


if __name__ == "__main__":
    main()
