"""Depth-gate measured vehicle surfaces inside a reviewed source-camera box."""

import numpy as np


def surface(depth, box, seed, near, far):
    """Bounded optical-Z band about the near quartile of a reviewed rear-panel seed."""
    x0, y0, x1, y1 = box
    u0, v0, u1, v1 = seed
    values = depth[v0:v1, u0:u1]
    values = values[np.isfinite(values) & (values > 0)]
    mask = np.zeros(depth.shape, dtype=bool)
    if len(values) < 6:
        return mask
    z = float(np.quantile(values, 0.25))
    patch = depth[y0:y1, x0:x1]
    mask[y0:y1, x0:x1] = (patch >= z - near) & (patch <= z + far)
    return mask


def kitti04_vehicle(depth):
    # Small, fixed, reviewed road-04 track. Outside this clip callers provide their own mask.
    if depth.shape != (370, 1226):
        raise ValueError("KITTI 04 native 1226x370 required")
    return surface(depth, (563, 150, 650, 222), (586, 170, 623, 199), 0.8, 3.3)


# Native CAM02 image boxes around one approaching white vehicle, reviewed on
# mapping exposures only. Earlier distant views have insufficient discrimination.
# (source index, centre x, top y, width, height). No interpolation across time.
RAW09 = {
    i: (cx - w // 2, y, cx + (w + 1) // 2, y + h)
    for i, cx, y, w, h in [
        (30, 570, 178, 23, 17),
        (31, 571, 178, 23, 17),
        (32, 570, 178, 24, 18),
        (33, 569, 179, 25, 18),
        (35, 568, 179, 26, 19),
        (36, 566, 179, 27, 19),
        (37, 563, 179, 29, 20),
        (38, 559, 179, 30, 21),
        (40, 550, 180, 33, 22),
        (41, 546, 179, 35, 25),
        (42, 545, 179, 36, 25),
        (43, 539, 179, 37, 26),
        (45, 528, 180, 41, 30),
        (46, 523, 180, 43, 31),
        (47, 516, 181, 45, 32),
        (48, 511, 183, 48, 33),
        (50, 499, 187, 59, 42),
    ]
}


def raw09_vehicle(depth, index):
    if index not in RAW09:
        return np.zeros(depth.shape, dtype=bool)
    x0, y0, x1, y1 = RAW09[index]
    dx, dy = (x1 - x0) // 6, (y1 - y0) // 6
    return surface(depth, RAW09[index], (x0 + dx, y0 + dy, x1 - dx, y1 - dy), 1.5, 2.5)


def mask_loss(code, box, source_wh):
    """Set the trainer's 'movable' label over the reviewed box at training scale."""
    if box is not None:
        h, w = code.shape
        x0, y0, x1, y1 = box
        sw, sh = source_wh
        code[
            y0 * h // sh : (y1 * h + sh - 1) // sh,
            x0 * w // sw : (x1 * w + sw - 1) // sw,
        ] = 2
    return code
