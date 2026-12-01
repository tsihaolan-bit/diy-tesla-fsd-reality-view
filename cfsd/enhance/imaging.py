"""CPU reference image operations, integer-centred OpenCV pixels, axial depth."""
import numpy as np


def mock(frame):
    """Estimate from static, supported neighbours. Boundaries never wrap around."""
    rgb = frame.rgb.astype(np.uint32)
    valid = (frame.support != 0) & (frame.dynamic == 0)
    h, w = valid.shape
    colours = np.pad(rgb, ((1, 1), (1, 1), (0, 0)))
    depths = np.pad(frame.depth, 1)
    padded = np.pad(valid, 1)
    total = np.zeros_like(rgb)
    count = np.zeros((h, w), dtype=np.uint16)
    for y, x in ((0, 1), (1, 0), (1, 1), (1, 2), (2, 1)):
        window = np.s_[y:y+h, x:x+w]
        same_surface = np.abs(depths[window] - frame.depth) <= 0.05
        include = padded[window] & (~valid | same_surface)
        total += colours[window] * include[..., None]
        count += include
    pred = (total // np.maximum(count[..., None], 1)).astype(np.uint8)
    usable = (count != 0) & (frame.dynamic == 0)
    return np.where(usable[..., None], pred, frame.rgb)


def correspond(current, key):
    """Return nearest key pixel and visibility; check support, motion and depth at both ends."""
    v, u = np.indices(current.depth.shape)
    pixels = np.stack((u, v, np.ones_like(u)), axis=-1)
    good = (current.support != 0) & (current.dynamic == 0)
    xyz = (pixels @ np.linalg.inv(current.K).T) * np.where(good, current.depth, 0)[..., None]
    transform = key.T_cw @ np.linalg.inv(current.T_cw)
    xyz = xyz @ transform[:3, :3].T + transform[:3, 3]
    proj = xyz @ key.K.T
    z = xyz[..., 2]
    uv = proj[..., :2] / np.where(z > 0, z, 1)[..., None]
    h, w = key.depth.shape
    good &= (z > 0) & (uv[..., 0] >= 0) & (uv[..., 0] <= w-1)
    good &= (uv[..., 1] >= 0) & (uv[..., 1] <= h-1)
    ix = np.rint(uv[..., 0]).clip(0, w-1).astype(int)
    iy = np.rint(uv[..., 1]).clip(0, h-1).astype(int)
    good &= (key.support[iy, ix] != 0) & (key.dynamic[iy, ix] == 0)
    good &= np.abs(key.depth[iy, ix] - z) <= 0.025 * z + 0.02
    return iy, ix, good
