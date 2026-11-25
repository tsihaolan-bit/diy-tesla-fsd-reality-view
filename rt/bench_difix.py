"""Difix speed on this GPU: eager vs torch.compile (no cudagraphs / with cudagraphs), sizes. Usage: bench_difix.py MODE WxH"""
import sys, time, torch
sys.path.insert(0, "/workspace/realityview")
from rv.difix import Difix
mode, size = sys.argv[1], sys.argv[2]
w, h = (int(v) for v in size.split("x"))
d = Difix("nvidia/difix_ref", (w, h), compile=(False if mode == "eager" else mode), stabilize=0)
img = torch.rand(720, 1280, 3, device="cuda")
ref = (torch.rand(360, 640, 3, device="cuda") * 255).byte()
for _ in range(8):
    d(img, ref)
torch.cuda.synchronize(); t = time.time()
for _ in range(30):
    d(img, ref)
torch.cuda.synchronize()
print(f"{mode} {size}: {(time.time() - t) / 30 * 1e3:.1f} ms", flush=True)
