"""Use F's private x64 toolchain and Torch's public extension loader in this process."""

import importlib
import importlib.metadata
import os
import re
import shutil
import subprocess
import sys
import types
from pathlib import Path


def prepend(name, paths):
    os.environ[name] = os.pathsep.join([*(str(p) for p in paths), os.environ.get(name, "")])


def private_windows_tools(root, cuda_version):
    """Accept an activated Developer shell or discover the unpacked F toolchain."""
    if os.name != "nt":
        return
    cl = shutil.which("cl.exe")
    if os.getenv("KITTI_MSVC"):
        cl = str(Path(os.environ["KITTI_MSVC"]) / "bin/Hostx64/x64/cl.exe")
    if not cl:
        cl = next(
            (
                str(p)
                for p in sorted(root.rglob("cl.exe"), reverse=True)
                if p.as_posix().lower().endswith("/hostx64/x64/cl.exe")
            ),
            None,
        )
    if not cl or not Path(cl).is_file():
        raise RuntimeError("Missing cl.exe: set KITTI_MSVC to the existing MSVC version directory")
    vc = Path(cl).parents[3]
    prepend("PATH", [Path(cl).parent])
    prepend("INCLUDE", [vc / "include"])
    prepend("LIB", [vc / "lib/x64"])
    if not shutil.which("rc.exe") or not any(
        (Path(d) / "kernel32.lib").is_file() for d in os.getenv("LIB", "").split(";") if d
    ):
        sdk = Path(os.environ["KITTI_WINSDK"]) if os.getenv("KITTI_WINSDK") else root
        lib = next(
            (
                p
                for p in sorted(sdk.rglob("kernel32.lib"), reverse=True)
                if p.as_posix().lower().endswith("/um/x64/kernel32.lib")
            ),
            None,
        )
        if not lib:
            raise RuntimeError(
                "Missing x64 kernel32.lib: set KITTI_WINSDK to the private Windows Kits root"
            )
        version, kits = lib.parents[2].name, lib.parents[4]
        prepend("PATH", [kits / "bin" / version / "x64"])
        prepend(
            "INCLUDE", [kits / "Include" / version / part for part in ("ucrt", "shared", "um", "winrt")]
        )
        prepend("LIB", [kits / "Lib" / version / part / "x64" for part in ("ucrt", "um")])
    os.environ.update(DISTUTILS_USE_SDK="1", VSCMD_ARG_TGT_ARCH="x64")
    nvcc = shutil.which("nvcc")
    locations = [
        os.getenv("KITTI_CUDA"),
        os.getenv("CUDA_HOME"),
        os.getenv("CUDA_PATH"),
        Path(nvcc).parents[1] if nvcc else None,
        Path(os.getenv("ProgramFiles", "C:/Program Files"))
        / "NVIDIA GPU Computing Toolkit/CUDA"
        / ("v" + cuda_version),
    ]
    if not any(loc and (Path(loc) / "bin/nvcc.exe").is_file() for loc in locations):
        locations.extend(p.parents[1] for p in root.rglob("nvcc.exe"))
    for location in locations:
        if location and (Path(location) / "bin/nvcc.exe").exists():
            cmd = Path(location) / "bin/nvcc.exe"
            info = subprocess.check_output([str(cmd), "--version"], text=True)
            if re.search(r"release " + re.escape(cuda_version) + r"\b", info):
                os.environ.update(CUDA_HOME=str(location), CUDA_PATH=str(location))
                prepend("PATH", [cmd.parent])
                print(info.strip(), flush=True)
                break
    else:
        raise RuntimeError(f"Missing nvcc matching torch.version.cuda={cuda_version}; set KITTI_CUDA")
    if not shutil.which("ninja"):
        candidates = [Path(sys.executable).parent, Path(sys.executable).parent / "Scripts"]
        candidates.extend(p.parent for p in root.rglob("ninja.exe"))
        prepend("PATH", candidates)
    for tool in ("cl", "link", "rc", "nvcc", "ninja"):
        path = shutil.which(tool)
        if not path:
            raise RuntimeError(f"Missing {tool} in private child PATH")
        print(f"{tool}: {path}", flush=True)


def load_and_probe(root, build):
    import torch

    if not torch.cuda.is_available():
        raise RuntimeError(
            f"CUDA device unavailable for gsplat rasterization (torch {torch.__version__})"
        )
    import gsplat

    version = importlib.metadata.version("gsplat")
    if version != "1.5.3":
        raise RuntimeError(f"Expected F's gsplat 1.5.3; found {version}")
    arch = torch.cuda.get_device_capability()
    print(
        f"{torch.cuda.get_device_name()} sm{arch[0]}{arch[1]} torch={torch.__version__} cuda={torch.version.cuda}",
        flush=True,
    )
    try:
        extension = importlib.import_module("gsplat.csrc")
    except (ImportError, OSError):
        private_windows_tools(root, torch.version.cuda)
        # Torch reads CUDA_HOME on import. Refresh it even if gsplat already imported cpp_extension.
        from torch.utils import cpp_extension as cpp

        if os.getenv("CUDA_HOME"):
            cpp.CUDA_HOME = os.environ["CUDA_HOME"]
        os.environ["TORCH_CUDA_ARCH_LIST"] = ".".join(map(str, arch))
        os.environ.setdefault("MAX_JOBS", "2")
        cuda = Path(gsplat.__file__).parent / "cuda"
        if os.getenv("KITTI_GSPLAT_SRC"):
            cuda = Path(os.environ["KITTI_GSPLAT_SRC"]) / "gsplat/cuda"
        glm = cuda / "csrc/third_party/glm"
        if not (glm / "glm/glm.hpp").is_file():
            raise RuntimeError(
                "Missing GLM headers. Set KITTI_GSPLAT_SRC to recursive checkout of gsplat v1.5.3"
            )
        build.mkdir(exist_ok=True, parents=True)
        sources = (
            sorted((cuda / "csrc").glob("*.cu"))
            + sorted((cuda / "csrc").glob("*.cpp"))
            + [cuda / "ext.cpp"]
        )
        includes = [cuda / "include", glm]
        cccl = Path(cpp.CUDA_HOME) / "include/cccl"
        if cccl.exists():
            includes.append(cccl)
        flags = ["-O2", "--use_fast_math", "--expt-relaxed-constexpr"]
        if os.name == "nt":
            flags += ["-DWIN32_LEAN_AND_MEAN", "-DNOMINMAX", "-Xcompiler=/utf-8"]
        extension = cpp.load(
            name="kitti51_gsplat",
            sources=list(map(str, sources)),
            extra_include_paths=list(map(str, includes)),
            build_directory=str(build),
            extra_cflags=["/O2", "/utf-8", "/DNOMINMAX"] if os.name == "nt" else ["-O2"],
            extra_cuda_cflags=flags,
            with_cuda=True,
            verbose=True,
        )
    backend = types.ModuleType("gsplat.cuda._backend")
    backend._C = extension
    sys.modules[backend.__name__] = backend
    # Same un-packed, degree-zero, classic rasterization and gradient path as train_gs.render.
    x = torch.tensor([[0.0, 0.0, 3.0]], device="cuda", requires_grad=True)
    q = torch.tensor([[1.0, 0.0, 0.0, 0.0]], device="cuda")
    colors = torch.ones((1, 1, 3), device="cuda", requires_grad=True)
    k = torch.tensor([[[30.0, 0.0, 16.0], [0.0, 30.0, 16.0], [0.0, 0.0, 1.0]]], device="cuda")
    im, alpha, _ = gsplat.rasterization(
        x,
        q,
        torch.full_like(x, 0.2),
        torch.ones_like(x[:, 0]) * 0.7,
        colors,
        torch.eye(4, device="cuda")[None],
        k,
        32,
        32,
        sh_degree=0,
        packed=False,
    )
    im.sum().backward()
    torch.cuda.synchronize()
    if not (alpha.max() > 0 and colors.grad.abs().sum() > 0 and torch.isfinite(x.grad).all()):
        raise RuntimeError("gsplat rasterization/backward probe failed")
    print(f"gsplat forward/backward passed; {extension.__file__}", flush=True)
