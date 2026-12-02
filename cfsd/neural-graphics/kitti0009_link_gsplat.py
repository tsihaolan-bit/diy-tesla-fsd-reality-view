"""Finish the CUDA objects already built in the private cache with Unicode-safe MSVC commands."""
import concurrent.futures
import os
from pathlib import Path
import subprocess
import sys

w = Path(sys.argv[1]).resolve()
old = w.parent / 'kitti-v75'
gs = old / 'env/Lib/site-packages/gsplat/cuda'
cache = w / 'torch-ext/gsplat_cuda'
stage = w / 'torch-ext/link-private'
stage.mkdir(exist_ok=True)
os.environ['VSLANG'] = '1033'
def compile_one(source):
    obj = stage / (source.stem + '.obj')
    if obj.is_file() and obj.stat().st_size > 0:
        return obj
    cmd = ['cl','/nologo','/MD','/std:c++20','/O2','/EHsc','/bigobj','/utf-8','/Zc:preprocessor',
           '/DTORCH_EXTENSION_NAME=gsplat_cuda','/DTORCH_API_INCLUDE_EXTENSION_H',
           '/I'+str(gs/'include'),'/I'+str(gs/'csrc/third_party/glm'),
           '/I'+str(Path(os.environ['CUDA_HOME'])/'include'),'/c',str(source),'/Fo'+str(obj)]
    with (stage/(source.stem+'.log')).open('wb') as f:
        rc = subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT).returncode
    if rc:
        obj.unlink(missing_ok=True)
        raise RuntimeError(source)
    print('built',obj.name,flush=True)
    return obj
with concurrent.futures.ThreadPoolExecutor(2) as pool:
    host=list(pool.map(compile_one, [*sorted((gs/'csrc').glob('*.cpp')),gs/'ext.cpp']))
device=sorted(cache.glob('*.cuda.o'))
if len(device)!=len(list((gs/'csrc').glob('*.cu'))):
    raise RuntimeError('CUDA objects incomplete')
lib=Path(os.environ['CUDA_HOME'])/'lib/x64'
dest=stage/'gsplat_cuda.pyd'
subprocess.run(['link','/NOLOGO','/DLL','/OUT:'+str(dest),*host,*device,'/LIBPATH:'+str(lib),
                'c10.lib','c10_cuda.lib','torch_cpu.lib','torch_cuda.lib','torch.lib',
                'torch_python.lib','cudart.lib','/INCLUDE:?warp_size@cuda@at@@YAHXZ'],check=True)
print(dest)
