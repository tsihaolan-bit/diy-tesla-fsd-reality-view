"""Abstain at depth discontinuities and poorly sampled surfaces, without filling any hole."""

import numpy as np


def confidence(depth):
    valid = depth > 0
    neighbors = np.pad(depth, 2)
    near = np.zeros(depth.shape, np.uint8)
    similar = np.zeros_like(near)
    tolerance = np.maximum(0.12, 0.04 * depth)
    for dy in range(5):
        for dx in range(5):
            if dy == 2 and dx == 2:
                continue
            z = neighbors[dy : dy + depth.shape[0], dx : dx + depth.shape[1]]
            near += (z > 0) & (z < depth - tolerance)
            similar += (z > 0) & (np.abs(z - depth) <= tolerance)
    # Reasons are independent bits. 0 also covers pixels with no original support.
    return (valid & (near >= 3)).astype("u1") + 2 * (valid & (similar < 3)).astype("u1")


def apply_guard(rgb, depth, support, dynamic, current):
    reason = confidence(depth)
    reject = reason != 0
    for data in (rgb, depth, support, dynamic, current):
        data[reject] = 0
    return reason
