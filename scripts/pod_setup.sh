#!/usr/bin/env bash
# One-time setup on a RunPod CUDA pod (runpod/pytorch cu128 torch 2.8 image). Run from the repo folder.
set -euo pipefail
export PATH=/usr/local/cuda/bin:$PATH
export PIP_ROOT_USER_ACTION=ignore PIP_BREAK_SYSTEM_PACKAGES=1   # disposable pod
# main env (system python, keeps the image's torch 2.8 cu128)
pip install -q opencv-python-headless "av>=14.1" "huggingface-hub>=1.0" safetensors "timm>=1.0.27,<1.1" pillow-heif \
  matplotlib click ninja
pip install -q --no-deps "git+https://github.com/apple-aiml-research/ml-depth-pro-2"
pip install -q --no-build-isolation "git+https://github.com/NVlabs/nvdiffrast"
pip install -q gsplat ultralytics pandas pyarrow awscli
export TORCH_CUDA_ARCH_LIST="12.0"
python -c "import torch, gsplat; from gsplat import rasterization; m=torch.zeros(4,3,device='cuda'); m[:,2]=5
q=torch.zeros(4,4,device='cuda'); q[:,0]=1
o,a,_=rasterization(m,q,torch.full((4,3),.1,device='cuda'),torch.ones(4,device='cuda'),torch.ones(4,3,device='cuda'),torch.eye(4,device='cuda')[None],torch.tensor([[[100.,0,32],[0,100,32],[0,0,1]]],device='cuda'),64,64)
print('gsplat ok', float(a.max()))"
python -c "import depth_pro_2, nvdiffrast.torch as dr, torch; dr.RasterizeCudaContext(); print('main env ok', torch.__version__)"
# Difix env: its own venv on top of the system torch (Difix pins diffusers 0.25 / hub 0.25)
[ -d /workspace/Difix3D ] || git clone -q --depth 1 https://github.com/nv-tlabs/Difix3D /workspace/Difix3D
uv venv -q --system-site-packages /workspace/difix-venv
VIRTUAL_ENV=/workspace/difix-venv uv pip install -q "diffusers==0.25.1" "huggingface-hub==0.25.1" "transformers==4.38.0" \
  "peft==0.9.0" einops accelerate "av>=14.1" opencv-python-headless
VIRTUAL_ENV=/workspace/difix-venv uv pip install -q aiohttp
VIRTUAL_ENV=/workspace/difix-venv uv pip install -q --no-deps lpips   # train_difix.py / train_nf.py loss
# uv ignores the system site-packages when resolving and pulls its own torch/CUDA/numpy into the venv:
# remove them so the venv uses the image's torch (gsplat/nvdiffrast are built against it)
PK=$(VIRTUAL_ENV=/workspace/difix-venv uv pip list 2>/dev/null | awk '{print $1}' | grep -E '^(torch|triton|numpy|nvidia-.*)$' | tr '\n' ' ')
[ -n "$PK" ] && VIRTUAL_ENV=/workspace/difix-venv uv pip uninstall -q $PK
/workspace/difix-venv/bin/python -c "import sys; sys.path.insert(0,'/workspace/Difix3D/src'); import pipeline_difix; print('difix env ok')"
