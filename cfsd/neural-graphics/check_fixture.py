"""Generate a four-marker DIY SPZ and INRIA PLY and compare independent CPU readbacks."""
import argparse
import gzip
import hashlib
import json
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np
from plyfile import PlyData

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "tools"))
from export_web3d import SH_C0, encode_spz, morton_order

# Labels are tied to geometry and colour. The offset origin tests signed int24.
XYZ = np.array([[-0.211, -0.123, -0.017], [1.251, 0, 0], [0, 2.501, 0], [0, 0, 3.751]])
RGB = np.array([[176, 170, 163], [251, 15, 23], [13, 241, 35], [29, 33, 253]], dtype=np.uint8)
SIGMA = np.array([[.11, .12, .15], [.27, .12, .08], [.09, .28, .13], [.14, .10, .31]])
QUAT = np.array([[1., 0, 0, 0], [.96, .23, .11, .04], [.85, .13, .38, .29], [.91, .25, .13, .24]])
QUAT /= np.linalg.norm(QUAT, axis=1, keepdims=True)
ALPHA = np.array([.30, .59, .79, .95])
RDF_SIGNS = np.array([1, -1, -1])
QUAT_SIGNS = np.array([1, 1, -1, -1])  # wxyz, conjugate by the RDF/RUB basis change


def write_ply(path):
    groups = [["x", "y", "z"], [f"f_dc_{i}" for i in range(3)], ["opacity"],
              [f"scale_{i}" for i in range(3)], [f"rot_{i}" for i in range(4)]]
    fields = sum(groups, [])
    rows = np.column_stack([XYZ * RDF_SIGNS, (RGB / 255 - .5) / SH_C0,
                            np.log(ALPHA / (1 - ALPHA)), np.log(SIGMA), QUAT * QUAT_SIGNS])
    header = ["ply", "format binary_little_endian 1.0", f"element vertex {len(rows)}",
              *[f"property float {name}" for name in fields], "end_header", ""]
    path.write_bytes("\n".join(header).encode("ascii") + rows.astype("<f4").tobytes())


def check(label, xyz, dc, logs, quat, logits, order, limits):
    rgb = np.clip(np.rint((.5 + SH_C0 * dc) * 255), 0, 255)
    cos_half = np.clip(np.abs(np.sum(quat * QUAT[order], axis=1)), 0, 1)
    errors = dict(xyz_m=float(np.max(abs(xyz - XYZ[order]))),
                  rgb8=float(np.max(abs(rgb - RGB[order]))),
                  log_scale=float(np.max(abs(logs - np.log(SIGMA[order])))),
                  rotation_deg=float(np.max(np.degrees(2 * np.arccos(cos_half)))),
                  alpha=float(np.max(abs(1 / (1 + np.exp(-logits)) - ALPHA[order]))))
    print(label, "count", len(xyz), "bbox_m", [xyz.min(0).tolist(), xyz.max(0).tolist()],
          "max_errors", json.dumps(errors))
    if xyz.shape != XYZ.shape or not all(value <= limit for value, limit in zip(errors.values(), limits)):
        raise ValueError(f"{label} exceeded fixture limits")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("wasm_module", type=Path)
    args = parser.parse_args()
    digest = hashlib.sha256(args.wasm_module.read_bytes()).hexdigest()
    if digest != "238f0a666478d64f2610246e01d2d0bab80f74e74c2a41e037be207440a06872":
        raise ValueError("Expected the pinned Niantic spz.js module (see RESULT.md)")
    args.directory.mkdir(parents=True, exist_ok=True)
    spz = args.directory / "axes.spz"
    ply = args.directory / "axes.ply"
    blob = encode_spz(XYZ, RGB, .1, scales=SIGMA, quats=QUAT, alphas=ALPHA)
    header = struct.unpack_from("<IIIBBBB", gzip.decompress(blob))
    if header != (0x5053474E, 2, 4, 0, 9, 0, 0):
        raise ValueError(f"Unexpected SPZ header {header}")
    spz.write_bytes(blob)
    write_ply(ply)

    output = subprocess.check_output(["node", str(HERE / "read_spz.mjs"), str(args.wasm_module), str(spz)], text=True)
    cloud = json.loads(output.strip().splitlines()[-1])
    def field(name, width):
        return np.asarray(cloud[name], dtype=float).reshape(len(XYZ), width)
    if cloud["sh"]:
        raise ValueError("Expected degree zero")
    check("SPZ v2 / Niantic RUB", field("positions", 3), field("colors", 3), field("scales", 3),
          field("rotations", 4)[:, [3, 0, 1, 2]], field("alphas", 1).ravel(),
          morton_order(XYZ.astype(np.float32)), [.5 / 512 + 1e-7, 1, 1 / 32 + 1e-6, 1.3, .5 / 255 + 1e-6])

    data = PlyData.read(ply)["vertex"]
    def columns(*names):
        return np.column_stack([data[name] for name in names]).astype(float)
    check("PLY / plyfile + viewer basis", columns("x", "y", "z") * RDF_SIGNS,
          columns("f_dc_0", "f_dc_1", "f_dc_2"), columns("scale_0", "scale_1", "scale_2"),
          columns("rot_0", "rot_1", "rot_2", "rot_3") * QUAT_SIGNS, data["opacity"],
          np.arange(len(XYZ)), [1e-6, 0, 1e-6, .05, 1e-6])

    # INRIA world-to-view conventions in camera_set.h. Eye = (0,-7,1.5) in the
    # viewer's imported scene; look along +Y with +Z up. Intrinsics are nominal.
    camera = dict(id=0, img_name="axes", width=1920, height=1080, fx=1000, fy=1000,
                  position=[0, 7, -1.5], rotation=[[1, 0, 0], [0, 0, -1], [0, 1, 0]])
    (args.directory / "camera.json").write_text(json.dumps([camera]), encoding="utf-8")
    for path in [spz, ply]:
        print(path.name, path.stat().st_size, hashlib.sha256(path.read_bytes()).hexdigest())
    print("PASS four paired markers; directional SH, device import and displayed axes untested")


if __name__ == "__main__":
    main()
