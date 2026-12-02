"""Materialize the exact HF Small weights from the published Depth Anything V2 Small checkpoint."""
import argparse
import hashlib
import importlib.util
from pathlib import Path
from urllib.request import urlopen

import torch
from transformers import DepthAnythingConfig, DepthAnythingForDepthEstimation, Dinov2Config


def sha256(path):
    with path.open("rb") as inp:
        return hashlib.file_digest(inp, "sha256").hexdigest()


def download(path, url, expected):
    if not path.exists() or sha256(path) != expected:
        with urlopen(url, timeout=90) as source, path.open("wb") as dest:
            while block := source.read(1 << 20):
                dest.write(block)
    if sha256(path) != expected:
        raise ValueError(f"Checksum mismatch for {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    root = parser.parse_args().work
    root.mkdir(parents=True, exist_ok=True)
    target = root / "depth-anything/Depth-Anything-V2-Small-hf"
    hf_sha = "3152477ce0d8d6978d76b995120de97cb5b928701fd0f817769f59e249a16b70"
    weight = target / "model.safetensors"
    if weight.exists() and sha256(weight) == hf_sha and (target / "config.json").is_file():
        return
    raw = root / "vits.pth"
    download(raw, "https://raw.githubusercontent.com/huylm231/3D-Object-Reconstruction/"
             "315f47f0a67d3027f74d999c58ac3b148d583aa7/models/depth_anything_v2_vits.pth",
             "715fade13be8f229f8a70cc02066f656f2423a59effd0579197bbf57860e1378")
    converter = root / "convert.py"
    download(converter, "https://raw.githubusercontent.com/huggingface/transformers/v4.47.1/"
             "src/transformers/models/depth_anything/convert_depth_anything_to_hf.py",
             "adede3d49fc6072c16785bf478c45ef45bcd4969cd49bebea497fce767d96588")
    spec = importlib.util.spec_from_file_location("hf_converter", converter)
    helpers = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helpers)
    back = Dinov2Config(hidden_size=384, num_attention_heads=6, image_size=518, patch_size=14,
                        out_indices=[3, 6, 9, 12], apply_layernorm=True, reshape_hidden_states=False)
    config = DepthAnythingConfig(backbone_config=back, reassemble_hidden_size=384, patch_size=14,
                                 fusion_hidden_size=64, neck_hidden_sizes=[48, 96, 192, 384])
    state = torch.load(raw, weights_only=True, map_location="cpu")
    for old, new in helpers.create_rename_keys(config):
        state[new] = state.pop(old)
    helpers.read_in_q_k_v(state, config)
    model = DepthAnythingForDepthEstimation(config)
    model.load_state_dict(state, strict=True)
    model.save_pretrained(target)
    if sha256(weight) != hf_sha:
        raise ValueError("Converted checkpoint differs from the published HF artifact")


if __name__ == "__main__":
    main()
