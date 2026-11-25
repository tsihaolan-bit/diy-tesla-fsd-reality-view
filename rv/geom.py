"""Small geometry helpers. Conventions:

- world / ego frames: x forward, y left, z up (nuScenes convention).
- camera frames: OpenCV, x right, y down, z forward.
- T_a_b maps points in frame b to frame a (4x4).
"""
import math

import numpy as np


def quat_to_rot(q):
    """Rotation matrix from a (w, x, y, z) quaternion."""
    w, x, y, z = (float(v) for v in q)
    n = math.sqrt(w * w + x * x + y * y + z * z)
    w, x, y, z = w / n, x / n, y / n, z / n
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])


def make_T(R, t):
    T = np.eye(4)
    T[:3, :3] = R
    T[:3, 3] = t
    return T


def inv_T(T):
    R, t = T[:3, :3], T[:3, 3]
    return make_T(R.T, -R.T @ t)


def look_at(eye, target, up=(0.0, 0.0, 1.0)):
    """World->camera transform (OpenCV camera) for a camera at `eye` looking at `target`."""
    eye, target, up = (np.asarray(v, dtype=np.float64) for v in (eye, target, up))
    f = target - eye
    f /= np.linalg.norm(f)
    r = np.cross(f, up)
    r /= np.linalg.norm(r)
    d = np.cross(f, r)
    R = np.stack([r, d, f])
    return make_T(R, -R @ eye)


def intrinsics(fx, fy, cx, cy):
    return np.array([[fx, 0, cx], [0, fy, cy], [0, 0, 1.0]])


def scale_K(K, sx, sy):
    K = K.copy()
    K[0] *= sx
    K[1] *= sy
    return K


def yaw_of(T_world_ego):
    f = T_world_ego[:3, 0]
    return math.atan2(f[1], f[0])


class ChaseCam:
    """Third-person camera behind and above the ego car, yaw smoothed like a game camera."""

    def __init__(self, back=10.5, up=4.8, ahead=10.0, look_h=0.6, yaw_smooth=0.15, pos_smooth=0.6):
        self.back, self.up, self.ahead, self.look_h = back, up, ahead, look_h
        self.yaw_smooth, self.pos_smooth = yaw_smooth, pos_smooth
        self.yaw = None
        self.pos = None

    def update(self, T_world_ego, ground_z):
        pos = T_world_ego[:3, 3].copy()
        pos[2] = ground_z
        yaw = yaw_of(T_world_ego)
        if self.yaw is None:
            self.yaw, self.pos = yaw, pos
        else:
            dy = (yaw - self.yaw + math.pi) % (2 * math.pi) - math.pi
            self.yaw += self.yaw_smooth * dy
            self.pos = self.pos + self.pos_smooth * (pos - self.pos)
        f = np.array([math.cos(self.yaw), math.sin(self.yaw), 0.0])
        eye = self.pos - self.back * f + np.array([0, 0, self.up])
        target = self.pos + self.ahead * f + np.array([0, 0, self.look_h])
        return look_at(eye, target)
