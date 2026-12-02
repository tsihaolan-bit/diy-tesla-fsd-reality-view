"""Compile the production Slang guide routine to a CPU library and check controlled pixels (Linux)."""
import argparse
import ctypes as ct
from pathlib import Path
import subprocess
import tempfile


def run(slangc, compiler, cases=None, includes=(), count=16):
    cases = cases or Path(__file__).with_name("guide_cases.slang")
    with tempfile.TemporaryDirectory() as work:
        source = Path(work) / "cases.cpp"
        library = Path(work) / "cases.so"
        subprocess.run([slangc, cases, "-target", "cpp", "-entry", "check",
                        *[arg for path in includes for arg in ("-I", str(path))],
                        "-matrix-layout-row-major", "-o", source], check=True)
        subprocess.run([compiler, "-std=c++17", "-O1", "-fPIC", "-shared", source,
                        "-o", library], check=True)
        check = ct.CDLL(str(library)).check
        class Buffer(ct.Structure):
            _fields_ = [("data", ct.c_void_p), ("count", ct.c_size_t)]
        rows = (ct.c_float * (count*12))()
        grid = (ct.c_uint32*6)(0, 0, 0, count, 1, 1)
        check(ct.byref(grid), None, ct.byref(Buffer(ct.addressof(rows), count*3)))
        return [list(rows[i*12:(i+1)*12]) for i in range(count)]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--slangc", default="slangc")
    p.add_argument("--cxx", default="c++")
    p.add_argument("--shaders", type=Path, help="capture-patched shader directory (strict ambiguous-surface sentinel)")
    args = p.parse_args()
    rows = run(args.slangc, args.cxx, includes=[args.shaders or Path(__file__).resolve().parents[1]])
    # Previous camera translated +0.625 in view space, focal length 32 pixels.
    # At Z=10 this gives +2px. A vehicle translated -1.25 gives -4px.
    # The quarter turn moves (-0.078125, 1) locally to (1, 0.078125).
    checks = [
        ("static with jitter", 0, 0, 0, 0), ("camera translation", 2, 0, 0, 0),
        ("tracked translation", -4, 0, 0, 7),
        ("tracked yaw", 32/9.078125+0.25, 32*(-0.234375)/9.078125+0.75, 0, 7),
        ("nearer prior depth", 0, 0, 1, 0), ("different owner", 0, 0, 1, 0),
        ("cut", 0, 0, 1, 0), ("off screen", 320, 0, 1, 0),
        ("sky translation", 0, 0, 0, -1), ("unresolved edge", 0, 0, 1, -2),
        ("same unknown asset", 0, 0, 0, -4), ("different unknown asset", 0, 0, 1, -4),
        ("new vehicle", -4, 0, 1, 7), ("overlapping boxes", 0, 0, 1, -2 if args.shaders else -4),
        ("isolated static", 0, 0, 1, -1), ("foreground neighbour", 0, 0, 0, 0),
    ]
    for row, (name, vx, vy, bias, owner) in zip(rows, checks):
        depth = 1 if name in {"sky translation", "unresolved edge", "isolated static"} else 0.9
        color = 0.25 if name == "isolated static" else 0.75
        expected = [(0,vx),(1,vy),(2,bias),(3,depth),(5,owner),(8,color)]
        if any(abs(row[i]-value)>0.0002 for i,value in expected):
            raise AssertionError(f"{name}: {row} expected {expected}")
    assert rows[0][6:8] == [32, 30], rows[0]  # previous sample accounts for both jitter phases
    print(f"{len(checks)} controlled per-pixel guide cases passed")


if __name__ == "__main__":
    main()
