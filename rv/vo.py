"""Single-camera ego motion from metric depth: ORB matches frame-to-frame, 3D (prev depth) -> 2D PnP RANSAC.
Also a ground-plane fit so the world has z up and the camera height is known."""
import numpy as np

from .geom import inv_T, make_T


def _unproject(pts, depth, K):
    u, v = pts[:, 0], pts[:, 1]
    ui = np.clip(np.round(u).astype(int), 0, depth.shape[1] - 1)
    vi = np.clip(np.round(v).astype(int), 0, depth.shape[0] - 1)
    d = depth[vi, ui].astype(np.float64)
    X = np.stack([(u - K[0, 2]) / K[0, 0] * d, (v - K[1, 2]) / K[1, 1] * d, d], 1)
    return X, d


def track(grays, depths, K, max_depth=40.0, log=print):
    """grays: list of uint8 (h, w); depths: matching metric depth (0 invalid). Returns [T_world_cam] (world = cam0)."""
    import cv2
    orb = cv2.ORB_create(3000, scaleFactor=1.2, nlevels=8, fastThreshold=12)
    bf = cv2.BFMatcher(cv2.NORM_HAMMING)
    poses = [np.eye(4)]
    kp0, des0 = orb.detectAndCompute(grays[0], None)
    vel = np.eye(4)
    fails = 0
    for i in range(1, len(grays)):
        kp1, des1 = orb.detectAndCompute(grays[i], None)
        T_rel = None
        if des0 is not None and des1 is not None and len(kp0) > 30 and len(kp1) > 30:
            m = [a for a, b in (x for x in bf.knnMatch(des0, des1, k=2) if len(x) == 2) if a.distance < 0.8 * b.distance]
            if len(m) > 40:
                p0 = np.float32([kp0[a.queryIdx].pt for a in m])
                p1 = np.float32([kp1[a.trainIdx].pt for a in m])
                X, d = _unproject(p0, depths[i - 1], K)
                ok = (d > 1.0) & (d < max_depth)
                if ok.sum() > 30:
                    res = cv2.solvePnPRansac(X[ok], p1[ok], K, None, reprojectionError=2.5, iterationsCount=300,
                                             confidence=0.999, flags=cv2.SOLVEPNP_EPNP)
                    good, rvec, tvec, inl = res
                    if good and inl is not None and len(inl) > 25:
                        idx = inl[:, 0]
                        _, rvec, tvec = cv2.solvePnP(X[ok][idx], p1[ok][idx], K, None, rvec, tvec, True,
                                                     flags=cv2.SOLVEPNP_ITERATIVE)
                        R, _ = cv2.Rodrigues(rvec)
                        T_rel = make_T(R, tvec[:, 0])  # prev-cam -> current-cam
                        if np.linalg.norm(T_rel[:3, 3]) > 4.0:  # > 4 m per frame: a bad solve
                            T_rel = None
        if T_rel is None:
            fails += 1
            T_rel = vel
        else:
            vel = T_rel
        poses.append(poses[-1] @ inv_T(T_rel))
        kp0, des0 = kp1, des1
    log(f"  VO: {len(grays)} frames, {fails} fell back to constant velocity")
    return poses


def ground_frame(depths, K, rows_from=0.6, max_d=25.0, iters=300, seed=0):
    """Fit the road plane in the first frames (camera coords). Returns T_cam_ego: ego frame on the ground below
    the camera, x forward along the road, z up; and the camera height."""
    rng = np.random.default_rng(seed)
    pts = []
    for d in depths:
        h, w = d.shape
        v, u = np.mgrid[int(h * rows_from):h:3, 0:w:3]
        z = d[v, u].astype(np.float64)
        ok = (z > 2) & (z < max_d)
        u, v, z = u[ok], v[ok], z[ok]
        pts.append(np.stack([(u - K[0, 2]) / K[0, 0] * z, (v - K[1, 2]) / K[1, 1] * z, z], 1))
    P = np.concatenate(pts)
    if len(P) < 100:
        n, h_cam = np.array([0, -1.0, 0]), 1.4
    else:
        best, bn, bd = 0, None, None
        for _ in range(iters):
            s = P[rng.choice(len(P), 3, replace=False)]
            n = np.cross(s[1] - s[0], s[2] - s[0])
            if np.linalg.norm(n) < 1e-6:
                continue
            n /= np.linalg.norm(n)
            if n[1] > 0:
                n = -n                      # normal pointing up = camera -y
            if n[1] > -0.8:                 # not a road-like plane
                continue
            dd = -n @ s[0]
            cnt = (np.abs(P @ n + dd) < 0.08).sum()
            if cnt > best:
                best, bn, bd = cnt, n, dd
        if bn is None:
            n, h_cam = np.array([0, -1.0, 0]), 1.4
        else:
            inl = P[np.abs(P @ bn + bd) < 0.08]
            c = inl.mean(0)
            _, _, vt = np.linalg.svd(inl - c)
            n = vt[2] if vt[2][1] < 0 else -vt[2]
            h_cam = float(n @ (np.zeros(3) - c))  # camera height above plane
    z_e = n / np.linalg.norm(n)
    x_e = np.array([0, 0, 1.0]) - z_e * z_e[2]
    x_e /= np.linalg.norm(x_e)
    y_e = np.cross(z_e, x_e)
    R_cam_ego = np.stack([x_e, y_e, z_e], 1)          # ego axes expressed in camera coords
    origin = -z_e * h_cam                              # ground point below the camera
    origin = origin - x_e * 1.9                        # rear axle ~1.9 m behind a windscreen camera
    return make_T(R_cam_ego, origin), h_cam
