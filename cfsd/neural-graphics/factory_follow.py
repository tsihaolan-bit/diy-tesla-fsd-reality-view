"""Render the trained factory with the KITTI follow/side cameras and continuous rover poses."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation, Slerp

from factory_capture import START, END, FPS, capture, rover
from factory_detail import project
from factory_map import NED, OPT, WINDOW, load_poses


def ease(value):
    u = np.clip(value, 0, 1)
    return u*u*(3-2*u)


def camera_offsets(t):
    # The KITTI rigs use (-12,8,0) and (-3,4.5,10) in Y-up metres.
    # Scale both to the indoor rover. Orbit around the look target as in follow-rear.
    factor = .20
    angle = np.deg2rad(18 * ease(t/3))
    target = np.array([8., 0., 0.]) * factor
    eye = target + np.array([-20*np.cos(angle), 8, -20*np.sin(angle)]) * factor
    side = ease((t-4.5)/2.5)
    eye = (1-side)*eye + side*np.array([-3., 4.5, 10.])*factor
    target = (1-side)*target + side*np.array([3., .5, 0.])*factor
    overhead = ease((t-9)/3)
    return ((1-overhead)*eye + overhead*np.array([-.95, 2.8, .65]),
            (1-overhead)*target + overhead*np.array([.32, 0, 0]))


def build(private, stage, snapped_control=False):
    root = private/'factory'
    world = load_poses(root/'raw')['lcam_front'] @ np.linalg.inv(OPT) @ NED
    world[:, :3, 3] -= world[WINDOW[0], :3, 3].copy()
    frames = world[START:END+1]
    times = np.arange(len(frames))/10
    rotation = Slerp(times, Rotation.from_matrix(frames[:, :3, :3]))
    # Smooth only the display camera's heading, with real pre/post-roll at both ends.
    headings = np.unwrap(np.arctan2(world[:, 1, 0], world[:, 0, 0]))
    headings = gaussian_filter1d(headings, 1.5)[START:END+1]
    tree = cKDTree(np.load(root/'bundle/static.npz')['xyz'])
    to_view = Rotation.from_euler('x', -90, degrees=True)
    sys.path.insert(0, str(private/'kitti-v75/diy/tools'))
    from export_web3d import encode_spz
    path = root/'robot/body-local.spz'
    path.parent.mkdir(exist_ok=True)
    if not path.exists():
        xyz, colors = rover()
        path.write_bytes(encode_spz(xyz, colors, .009))
    assets = [dict(id=0, path='../map.spz'), dict(id=1, path='../../robot/body-local.spz')]
    instances = [dict(splatSetId=0, name='factory', show=True, position=[0,0,0], rotation=[-90,0,0], scale=[1,1,1])]
    cameras, keys, clearance, old_error, smooth_error = [], [], [], [], []
    roof = np.array([.03, 0., -.18])
    frame_count = int(4.4*FPS) if snapped_control else (END-START)*FPS//10
    for n in range(frame_count):
        t = n/FPS
        p = np.array([np.interp(t,times,axis) for axis in frames[:,:3,3].T])
        body = rotation(t)
        # This same transform places both the visible chassis and its temporal motion guide.
        nearest = int(np.rint(t*10))
        origin = to_view.apply(p)
        model_origin = to_view.apply(frames[nearest,:3,3]) if snapped_control else origin
        model_rotation = Rotation.from_matrix(frames[nearest,:3,:3]) if snapped_control else body
        pose = to_view*model_rotation
        euler = pose.as_euler('xyz', degrees=True)
        instances.append(dict(splatSetId=1, name=f'rover-{n}', show=n==0,
                              position=model_origin.tolist(), rotation=euler.tolist(), scale=[1,1,1]))
        yaw = np.interp(t,times,headings)
        heading = Rotation.from_euler('y',yaw)
        ground = origin - [0,.60,0]
        eye_local, target_local = camera_offsets(t)
        eye = ground + heading.apply(eye_local)
        target = ground + heading.apply(target_local)
        camera = dict(eye=eye.tolist(), ctr=target.tolist(), up=[0,1,0], fov=60, clip=[.07,65], dofMode=0)
        cameras.append(camera)
        clearance.append(float(tree.query(to_view.inv().apply(eye))[0]))
        body_yaw = float(np.arctan2(model_rotation.as_matrix()[1,0],model_rotation.as_matrix()[0,0]))
        center = model_origin+pose.apply([0,0,-.34])
        keys.append(dict(t=t,eye=camera['eye'],ctr=camera['ctr'],layer=n+1,exposure=nearest,
                         boxes=[[1,*center.tolist(),body_yaw,.34,.29,.25]]))
        expected = to_view.apply(p+body.apply(roof))
        snapped = to_view.apply(frames[nearest,:3,3]+frames[nearest,:3,:3]@roof)
        rendered = model_origin + Rotation.from_euler('xyz',euler,degrees=True).apply(roof)
        uv,depth = project(np.array([expected,snapped,rendered]), camera)
        if min(depth)<=0 or not (0<uv[0,0]<1920 and 0<uv[0,1]<1080):
            raise ValueError(f'Rover outside camera at {t}')
        old_error.append(float(np.linalg.norm(uv[1]-uv[0])))
        smooth_error.append(float(np.linalg.norm(uv[2]-uv[0])))
    if min(clearance)<.12:
        raise ValueError(f'Insufficient camera clearance: {min(clearance):.3f} m')
    stats = dict(fps=FPS, frames=len(keys), sensor_hz=10, min_camera_clearance_m=min(clearance),
                 snap_p95_px=float(np.percentile(old_error,95)), smooth_p95_px=float(np.percentile(smooth_error,95)))
    print(json.dumps(stats), flush=True)
    if not snapped_control:
        (root/stage/'follow-poses.json').write_text(json.dumps(stats,indent=2))
    scene = dict(version=8,camera=cameras[0],cameras=cameras,splatSets=assets,splats=instances,
                 renderer=dict(pipeline=3,lightingEnabled=False,dlssEnabled=False,dlssSizeMode=1),
                 diyCapture=True,diyReplay=keys,diyMotion=dict(version=1,source='interpolated-simulator-poses'))
    return scene, clearance


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('private',type=Path)
    parser.add_argument('mode',choices=['native','srq','poses','snap-control'])
    args=parser.parse_args()
    private=args.private.resolve()
    stage='train30000'
    data=build(private,stage,snapped_control=args.mode=='snap-control')
    if args.mode!='poses':
        mode='native' if args.mode=='snap-control' else args.mode
        capture(private,stage,mode,project_data=data,folder='follow-'+args.mode)
