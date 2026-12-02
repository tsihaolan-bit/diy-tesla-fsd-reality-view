"""Load an x64 compiler for this process and keep any downloaded tools local."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from urllib.request import urlopen


def build_program(cache, name, version):
    if shutil.which(name):
        return
    wheel = cache / f"{name}-{version}"
    binary = Path(name) / "data" / "bin"
    program = binary / f"{name}.exe"
    if not (wheel / program).is_file():
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            stage = Path(tmp) / "wheel"
            subprocess.run([sys.executable, "-m", "pip", "install", "--only-binary=:all:", "--no-deps",
                            "--target", str(stage), f"{name}=={version}"], check=True)
            if not (stage / program).is_file():
                raise FileNotFoundError(stage / program)
            stage.rename(wheel)
    os.environ["PATH"] = str(wheel / binary) + os.pathsep + os.environ["PATH"]


def compiler_setup(cache):
    root = os.getenv("ProgramFiles(x86)")
    if root:
        vswhere = Path(root) / "Microsoft Visual Studio/Installer/vswhere.exe"
        if vswhere.is_file():
            path = subprocess.check_output([vswhere, "-latest", "-products", "*", "-requires",
                                            "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
                                            "-property", "installationPath", "-utf8"]).decode("utf-8-sig").strip()
            if path:
                vcvars = Path(path) / "VC/Auxiliary/Build/vcvars64.bat"
                if vcvars.is_file():
                    return vcvars

    setup = cache / "msvc-2022" / "setup_x64.bat"
    if not setup.is_file():
        revision = "891224822aa102c266e940a31ea194c6b5d62e56"
        url = f"https://raw.githubusercontent.com/marcotaubmann/portable-msvc/{revision}/portable-msvc.py"
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            stage = Path(tmp)
            helper = stage / "portable-msvc.py"
            with urlopen(url, timeout=60) as response:
                contents = response.read()
            if hashlib.sha256(contents).hexdigest() != "49a81ceb9528e4f9f594aca7e80ae096b77c784ad6092df764cdf17e316cc43a":
                raise ValueError("portable MSVC downloader SHA-256 mismatch")
            helper.write_bytes(contents)
            print("Preparing private Microsoft x64 build tools. Review the Microsoft license when prompted.", flush=True)
            # The helper verifies the vendor package hashes and extracts them here.
            subprocess.run([sys.executable, "-B", "-u", helper, "--vs", "2022", "--host", "x64", "--target", "x64"],
                           cwd=stage, check=True)
            if not (stage / "msvc" / setup.name).is_file():
                raise FileNotFoundError(stage / "msvc" / setup.name)
            (stage / "msvc").rename(setup.parent)
    return setup


def activate(cache):
    ready = (shutil.which("cl") and shutil.which("rc") and os.environ.get("INCLUDE") and os.environ.get("LIB")
             and os.getenv("VSCMD_ARG_TGT_ARCH", "x64").lower() in ("x64", "amd64"))
    if not ready:
        setup = compiler_setup(cache)
        cmd = os.environ["COMSPEC"]
        env = dict(os.environ, CFSD_VC_ENV=str(setup))
        # /u makes 'set' emit UTF-16, including paths outside the local console code page.
        result = subprocess.check_output(f'"{cmd}" /d /u /c call "%CFSD_VC_ENV%" >nul && set', env=env)
        for line in result.decode("utf-16-le").splitlines():
            name, separator, value = line.partition("=")
            if separator and name and name.upper() != "CFSD_VC_ENV":
                os.environ[name] = value
        if not shutil.which("cl") or not shutil.which("rc"):
            raise OSError(f"x64 cl.exe or rc.exe was unavailable after calling {setup}")
    build_program(cache, "cmake", "3.31.10")
    build_program(cache, "ninja", "1.13.0")
