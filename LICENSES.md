# Licences

DIY Tesla FSD Reality View is a fan-made DIY project inspired by the Reality View in Tesla FSD v15.
**Not affiliated with or endorsed by Tesla.** "Tesla" and "FSD" are trademarks of Tesla, Inc. and are used here only to
describe what inspired the project.

Each part of this release keeps its own licence. The source texts below were re-checked on 2026-11-24 (America/Halifax).

| Part | Where it is in the release | Licence | Source text |
|---|---|---|---|
| Our code (pipeline, live server, browser viewer, tools, scripts, tests) | `diy-tesla-fsd-reality-view-code.zip` | Apache License 2.0 (`LICENSE`) | https://www.apache.org/licenses/LICENSE-2.0.txt |
| Argoverse 2 scenes: Pittsburgh `04994d08-156c-3018-9717-ba0e29be8153`, Miami `182ba3f7-b89a-36cc-ae40-32a341b0d3e9` (3D maps, moving-object points, front photos, thumbnails, vehicle tracks) and every video and image in `media/` | `diy-tesla-fsd-reality-view-site.zip` (`scenes/`, `media/`), `media/` | CC BY-NC-SA 4.0, © 2018-2022 Argo AI, LLC. Non-commercial; adaptations must be shared under the same licence | https://argoverse.github.io/user-guide/terms_and_conditions.html, https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode |
| `weights/difix_ft.pt` (fine-tuned from `nvidia/difix_ref`) and `weights/nf.pt` (distilled from `difix_ft.pt`) | `diy-tesla-fsd-reality-view-weights.zip` | NVIDIA License (research or evaluation use only, §3.3) together with the Stability AI Community License of the SD-Turbo base | `LICENSE-NVIDIA-difix_ref.txt` = https://huggingface.co/nvidia/difix_ref/blob/main/LICENSE.txt ; `LICENSE-StabilityAI-Community-sd-turbo.md` = https://huggingface.co/stabilityai/sd-turbo/blob/main/LICENSE.md |
| Ego-car 3D model (`assets/car.glb` in the code and site, `weights/car_mesh.npz`) | code, site, weights | **Unverified.** A third-party GLB of a 2024 Model 3 (attributed to "RBLXSupercars"), copied from a third-party GitHub repository: https://raw.githubusercontent.com/erictfree/Carbon-Footprint-AI-Visualizer/af4bef33ca371b24c1f043486f09a13571f4919b/models/tesla-model-3-2024/source/2024_tesla_model_3.glb . Its original source and licence have not been confirmed, and the car's design and badges may be Tesla trade dress or trademarks. No licence is granted for it by this release. The author, licence and source fields and the source-named node names that were embedded in car.glb were removed; its geometry, material and texture data are unchanged. | none confirmed |
| Traffic vehicle models (`assets/traffic/*.opt.glb`, `weights/traffic_mesh.npz`) | code, site, weights | CC0 1.0 (tevy.dev) | https://tevy.dev/models/ (yellow-taxi, hatchback, suv, pickup-truck, delivery-van, city-bus, cargo-hauler-van, sport-motorcycle, city-bicycle), https://creativecommons.org/publicdomain/zero/1.0/ |
| three.js r180 (loaded from cdn.jsdelivr.net, not bundled) | viewer | MIT | https://github.com/mrdoob/three.js/blob/dev/LICENSE |
| Spark 2.4.0 Gaussian-splat renderer (loaded from cdn.jsdelivr.net, not bundled) | viewer | MIT | https://github.com/sparkjsdev/spark/blob/main/LICENSE |

## Dependencies that are not shipped

You download these yourself, under their own terms, when you run the pipeline:

| Dependency | Used for | Licence |
|---|---|---|
| NVIDIA Difix3D+ `difix_ref` (base model) and code | 1-step diffusion fixer | NVIDIA License, research or evaluation only (https://huggingface.co/nvidia/difix_ref, https://github.com/nv-tlabs/Difix3D) |
| Stability AI SD-Turbo (inside `difix_ref`) | base of the diffusion fixer | Stability AI Community License (https://huggingface.co/stabilityai/sd-turbo) |
| Apple Depth Pro 2 (`apple/DepthPro2-L`, `apple/DepthPro2-focal`) | metric depth per camera | code: Apple sample-code licence (https://github.com/apple-aiml-research/ml-depth-pro-2/blob/main/LICENSE); weights: Apple Machine Learning Research Model licence, research only (https://github.com/apple-aiml-research/ml-depth-pro-2/blob/main/LICENSE_MODEL) |
| SegFormer B3 (ADE20k) | sky / vehicle masks | NVIDIA Source Code License for SegFormer, non-commercial (https://github.com/NVlabs/SegFormer/blob/master/LICENSE) |
| YOLO11x-seg (`ultralytics`) | moving-object masks during fusion | AGPL-3.0 (https://github.com/ultralytics/ultralytics/blob/main/LICENSE) |
| LPIPS (VGG16) | training loss | BSD-2-Clause (https://github.com/richzhang/PerceptualSimilarity) |
| Argoverse 2 Sensor data | input drives | CC BY-NC-SA 4.0 (see above) |

## In short

- The code is Apache-2.0: use it as you like under that licence.
- The scenes, videos and images are CC BY-NC-SA 4.0 (Argoverse 2): non-commercial only, with attribution, share-alike.
- The weights are for **research or evaluation only, non-commercial** (NVIDIA License §3.3 + Stability AI Community License).
- The ego-car model has no confirmed licence.
