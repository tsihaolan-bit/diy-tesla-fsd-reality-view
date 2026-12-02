"""State needed to resume the original 0-Difix-round KITTI training run."""

import os
from pathlib import Path

import numpy as np
import torch


def save(path, key, step, params, optimizers, exposure, exposure_opt, strategy):
    state = {
        "key": key,
        "step": step,
        "params": params.state_dict(),
        "optimizers": {k: o.state_dict() for k, o in optimizers.items()},
        "exposure": exposure.detach(),
        "exposure_opt": exposure_opt.state_dict(),
        "strategy": strategy,
        "numpy_rng": np.random.get_state(),
        "torch_rng": torch.get_rng_state(),
        "cuda_rng": torch.cuda.get_rng_state() if exposure.is_cuda else None,
    }
    tmp = Path(path).with_suffix(".tmp")
    torch.save(state, tmp)
    os.replace(tmp, path)


def restore(path, key, params, optimizers, exposure, exposure_opt, strategy):
    if not Path(path).exists():
        return 0
    # Private checkpoint written by this launcher. Never load external pickle files.
    state = torch.load(path, map_location="cpu", weights_only=False)
    if state["key"] != key:
        raise ValueError("Checkpoint belongs to different observations, software or training options")
    with torch.no_grad():
        for name, param in params.items():
            # MCMC may have changed the number of Gaussians since initialization.
            param.data = state["params"][name].to(param.device)
            optimizers[name].load_state_dict(state["optimizers"][name])
        exposure.copy_(state["exposure"])
    exposure_opt.load_state_dict(state["exposure_opt"])
    strategy.clear()
    strategy.update(state["strategy"])
    np.random.set_state(state["numpy_rng"])
    torch.set_rng_state(state["torch_rng"].cpu())
    if exposure.is_cuda:
        torch.cuda.set_rng_state(state["cuda_rng"].cpu())
    return state["step"]
