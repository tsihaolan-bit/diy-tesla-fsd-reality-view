"""Launch one isolated Windows route; perf_counter includes interpreter startup."""
import argparse
import os
from pathlib import Path
import subprocess
import time

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("route", choices=["light","diy"])
parser.add_argument("work", type=Path)
parser.add_argument("out", type=Path)
a = parser.parse_args()
w, out = a.work.resolve(), a.out.resolve()
out.mkdir(parents=True, exist_ok=False)
env = dict(os.environ, COMPARE_WORK=str(w), COMPARE_OUT=str(out), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
           RV_DEVICE="cuda", HF_HUB_OFFLINE="1", HF_HOME=str(w/"cache/hf"), TORCH_EXTENSIONS_DIR=str(w/"cache/torch-ext"),
           YOLO_CONFIG_DIR=str(w/"cache/yolo"), MPLCONFIGDIR=str(w/"cache/mpl"), XDG_CACHE_HOME=str(w/"cache"),
           TORCH_HOME=str(w/"cache/torch"), TEMP=str(w/"temp"), TMP=str(w/"temp"), OMP_NUM_THREADS="3", OPENBLAS_NUM_THREADS="1")
exe = w / "env/Scripts/python.exe"
with (out/"run.log").open("wb") as log:
    env["COMPARE_START"] = str(time.perf_counter())
    subprocess.run([str(exe), "-Bu", str(Path(__file__).with_name(f"compare_{a.route}.py").resolve())],
                   cwd=w, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
