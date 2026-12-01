"""Compare independent CPU z-buffers against D and prepare the same cameras for vkgs."""
import argparse
import os
from pathlib import Path
import shutil
from PIL import Image
import numpy as np

from verify_scene import HERE, WASM, child, morton_order, niantic, read, require, sha, write

# Original viewer/viewer3d.html PRESETS mapped from (front, up, right) to ego FLU.
OFFSETS = {"follow": ([-12, 0, 8], [8, 0, 0]), "side": ([-3, -10, 4.5], [3, 0, .5]),
           "top": ([7.99, 0, 46], [8, 0, 0])}
FLIP = np.diag([1., -1., -1.])


def rigid(matrix):
    t = np.asarray(matrix, dtype=float).reshape(4, 4)
    r = t[:3, :3]
    require(np.isfinite(t).all() and np.allclose(t[3], [0, 0, 0, 1]) and
            np.allclose(r.T @ r, np.eye(3), atol=2e-5) and np.isclose(np.linalg.det(r), 1, atol=2e-5),
            "invalid right-handed rigid camera")
    return t


def project(points, t, k):
    t = rigid(t)
    camera = (np.asarray(points) - t[:3, 3]) @ t[:3, :3]
    z = camera[:, 2]
    with np.errstate(divide="ignore", invalid="ignore"):
        uv = (camera @ np.asarray(k).T)[:, :2] / z[:, None]
    return uv, z


def render(xyz, colors, t, k, wh):
    uv, z = project(xyz, t, k)
    w, h = wh
    ids = np.flatnonzero((z > 0) & (uv >= 0).all(1) & (uv < [w,h]).all(1))
    u, v = np.floor(uv[ids]).astype(int).T
    pix = w*v + u
    order = np.lexsort((ids, z[ids], pix))
    _, first = np.unique(pix[order], return_index=True)
    take = order[first]
    image = np.zeros((h,w,3), dtype=np.uint8)
    image[v[take],u[take]] = colors[ids[take]]
    return image


def look(ego, name):
    ego = rigid(ego)
    yaw = np.arctan2(ego[1,0], ego[0,0])
    c, s = np.cos(yaw), np.sin(yaw)
    heading = np.array([[c,-s,0],[s,c,0],[0,0,1]])
    eye, target = [heading @ p + ego[:3,3] for p in OFFSETS[name]]
    forward = target-eye
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, [0,0,1])
    right /= np.linalg.norm(right)
    t = np.eye(4)
    t[:3,:3] = np.column_stack([right, np.cross(forward,right), forward])
    t[:3,3] = eye
    return rigid(t)


def inria(t, i, k, wh):
    # Pinned camera_set.h flips world Y/Z on import. Decoded DIY SPZ retains raw FLU numbers.
    return dict(id=i, img_name=f"view-{i}", width=wh[0], height=wh[1], fx=k[0,0], fy=k[1,1],
                position=(FLIP @ t[:3,3]).tolist(), rotation=(FLIP @ t[:3,:3]).tolist())


def imported(preset):
    r = np.asarray(preset["rotation"])
    forward = FLIP @ r[:,2]
    up = -FLIP @ r[:,1]
    m = np.eye(4)
    m[:3, :3] = np.column_stack([np.cross(forward, up), -up, forward])
    m[:3, 3] = FLIP @ preset["position"]
    return rigid(m)


def witnesses():
    # Known translated camera in local FLU looks along +X, right=-Y, down=-Z.
    t = [[0,0,1,3],[-1,0,0,-2],[0,-1,0,1],[0,0,0,1]]
    xyz = [[7,-2,1],[7,-3,1],[7,-2,2]]
    k = np.array([[80,0,48.5],[0,80,32.5],[0,0,1.]])
    expected = [[48.5,32.5],[68.5,32.5],[48.5,12.5]]
    t = rigid(t)
    p = inria(t, 0, k, (97,65))
    uv, z = project(xyz, imported(p), k)
    require(np.allclose(uv, expected) and np.all(z==4), "camera/marker axis mismatch")
    rgb = [[255,60,60],[40,240,80],[40,110,255]]
    return dict(T_world_camera=t.tolist(), K=k.tolist(), xyz=xyz, rgb=rgb, expected_uv=expected, actual_uv=uv.tolist())


def known_point(capture, trajectory):
    known = read(capture/"known_point.json")
    doc = read(capture/"capture.json")
    f = next(row for row in doc["frames"] if row["frame_id"]==known["frame_id"])
    obs = next(o for g in trajectory["groups"] for o in g["observations"] if o["frame_id"]==f["frame_id"])
    require(f["timestamp_ns"]==known["timestamp_ns"]==obs["timestamp_ns"], "known point time mismatch")
    calibration = read(capture/"calibration.json")["cameras"][f["camera_id"]]
    b_pose = rigid(f["T_world_ego"]) @ rigid(calibration["T_ego_cam"])
    d_pose = rigid(trajectory["T_source_world_local"]) @ rigid(obs["T_world_camera"])
    require(np.allclose(b_pose, d_pose, atol=1e-6, rtol=0), "B/D camera pose mismatch")
    k = np.asarray(f["K"]).copy()
    k[:2,2] += .5  # B integer centres -> D half-integer
    world = known["source_world_point_m"]
    uv,z = project([world], d_pose, k)
    want = np.asarray(known["pixel_col_row"])+.5
    error = float(np.max(abs(uv[0]-want)))
    require(error < 1e-6 and abs(z[0]-known["optical_depth_m"]) < 1e-6, "B/D pixel mismatch")
    return dict(frame_id=f["frame_id"], capture_ns=f["timestamp_ns"], known_point_sha256=sha(capture/"known_point.json"),
                source_xyz_m=world, source_K_integer=f["K"], T_source_world_camera=d_pose.tolist(),
                expected_uv=want.tolist(), actual_uv=uv[0].tolist(), error_px=error, z_m=z[0])


def data_points(root):
    with np.load(root/"bundle/static.npz") as a, np.load(root/"bundle/objects/current.npz") as b:
        return np.vstack((a["xyz"], b["xyz"])), np.vstack((a["rgb"], b["rgb"]))


def spz_points(web_folder, build_folder, wasm):
    tl=read(web_folder/"timeline.json")
    inputs=[(tl["static"],"static.npz"),(tl["frames"][0]["objects"],"objects/current.npz")]
    clouds=[]
    for name, source in inputs:
        decoded=niantic(child(web_folder,name),wasm)
        with np.load(build_folder/"bundle"/source) as data:
            xyz=data["xyz"]
        order=morton_order(xyz) if len(xyz)>1 else np.arange(len(xyz))
        pos=np.empty(xyz.shape, dtype=float)
        rgb=np.empty(xyz.shape,dtype=np.uint8)
        pos[order]=np.asarray(decoded["positions"]).reshape(-1,3)
        dc=np.asarray(decoded["colors"]).reshape(-1,3)
        rgb[order]=np.rint(np.clip(.5+.28209479177387814*dc,0,1)*255)
        clouds.append((pos,rgb))
    return tuple(np.vstack(part) for part in zip(*clouds))


def d_views(build, web, out, wasm):
    rows = []
    for item in read(build/"index.json")["snapshots"]:
        root = child(build, item["path"])
        xyz, colors = data_points(root)
        meta = read(root/"source.json")
        decoded=spz_points(child(web,item["path"]),root,wasm) if wasm else None
        for view, spec in meta["views"].items():
            t, k = rigid(spec["T_world_camera"]), np.asarray(spec["K"])
            image = render(xyz, colors, t, k, spec["size"])
            ref = np.array(Image.open(child(root,spec["rgb"])).convert("RGB"))
            support = np.array(Image.open(child(root,spec["support"]))) != 0
            diff = np.abs(image.astype(int)-ref)
            changed = np.any(diff != 0,axis=2)
            rejected = np.array(Image.open(child(root,spec["rejection"]))) != 0 if spec.get("rejection") else np.zeros_like(support)
            # D may reject depth edges; compare only the published supported pixels for acceptance.
            supported_error = diff[support]
            ids = np.flatnonzero((project(xyz,t,k)[1] > 1))[:300]
            require(len(ids)>=3, "too few points in front")
            u1,_ = project(xyz[ids], t, k)
            p = inria(t,0,k,spec["size"])
            u2,_ = project(xyz[ids], imported(p), k)
            err = float(np.max(abs(u1-u2)))
            require(err < 1e-6, "preset orientation differs")
            name = f"{item['path']}-{view}"
            Image.fromarray(image).save(out/(name+".png"))
            Image.fromarray(np.max(diff,axis=2).astype("u1")).save(out/(name+"-diff.png"))
            rows.append(dict(snapshot_id=item["snapshot_id"], view=view, size=spec["size"],
                             rgb_sha256=sha(child(root,spec["rgb"])), source_points=len(xyz), tested_points=len(ids),
                             max_pose_projection_px=err, supported_pixels=int(support.sum()),
                             supported_mismatch_pixels=int(np.any(supported_error!=0,axis=1).sum()),
                             all_mismatch_pixels=int(changed.sum()), mismatch_without_rejection=int((changed & ~rejected).sum()),
                             reference=name+".png", difference=name+"-diff.png"))
            if decoded is not None:
                quantized=render(*decoded,t,k,spec["size"])
                u0,z0=project(xyz,t,k)
                uq,zq=project(decoded[0],t,k)
                inside=(z0>0)&(zq>0)&(u0>=0).all(1)&(u0<spec["size"]).all(1)
                require(inside.any(),"no visible source points for SPZ comparison")
                rows[-1]["quantized_spz"]=dict(compared_points=int(inside.sum()),
                    max_axis_projection_px=float(abs(u0[inside]-uq[inside]).max()),
                    crossed_pixel=int(np.any(np.floor(u0[inside])!=np.floor(uq[inside]),axis=1).sum()),
                    supported_different_rgb_pixels=int(np.any(quantized[support]!=ref[support],axis=1).sum()))
                Image.fromarray(quantized).save(out/(name+"-spz.png"))
    return rows


def sequence(build, web, out, viewer=None):
    traj = read(build/"trajectory.json")
    index = read(build/"index.json")
    wh = (1920,1080)
    focal = wh[1]/(2*np.tan(np.pi/6))  # pinned viewer's default 60 degree vertical FoV
    k = np.array([[focal,0,wh[0]/2],[0,focal,wh[1]/2],[0,0,1]])
    samples = []
    for g in traj["groups"]:
        obs = g["observations"][0]
        samples.append(dict(epoch_ns=g["epoch_ns"], source_frame=obs["frame_id"],
                            observed_until_ns=g["observed_until_ns"], retained=g["retained"],
                            cameras={name:look(obs["T_we"],name).tolist() for name in OFFSETS}))
    write(out/"trajectory.json", dict(format="diy-f-trajectory/2", units="m", world="local FLU", optical="RDF",
                                    pixel_center="half_integer", size=wh, K=k.tolist(), groups=samples))
    rows = []
    for item in index["snapshots"]:
        root = child(build, item["path"])
        dst = child(web, item["path"])
        tl = read(dst/"timeline.json")
        meta = read(root/"source.json")
        xyz, colors = data_points(root)
        # Replay historical poses ending at this cutoff against one frozen snapshot.
        eligible = [g for g in traj["groups"] if int(g["observed_until_ns"]) <= int(item["observation_cutoff_ns"])]
        poses = eligible[-3:]
        at = poses[-1]
        shots = [("follow", poses+[at]), ("top",[at]), ("side",[at])]
        scene_files = [child(dst,tl["static"])]
        if meta["dynamic_points"]:
            scene_files.append(child(dst,tl["frames"][0]["objects"]))
        for mode, groups in shots:
            folder = out / (item["path"]+"-"+mode)
            folder.mkdir()
            presets, frames = [], []
            cfg = ['SEQUENCE "load"', '--sequenceframes 8', '--sequenceaverages 1', '--sequenceresetframes 0',
                   '', 'SEQUENCE "camera setup"', '--loadCameraPresets "cameras.json"', '--sequenceframes 2']
            for i,g in enumerate(groups):
                t = look(g["observations"][0]["T_we"], mode)
                preset = inria(t,len(presets),k,wh)
                if not presets or presets[-1]["position"]!=preset["position"] or presets[-1]["rotation"]!=preset["rotation"]:
                    presets.append(preset)
                require(np.allclose(t, imported(preset)), "vkgs basis mismatch")
                cfg += ['', f'SEQUENCE "pose-{i}"', f'--activateCameraPreset {len(presets)}', '--sequenceframes 4',
                        '', f'SEQUENCE "capture-{i}"', '--saveImageBuffer 0', f'--saveImage "p{i}.png"', '--sequenceframes 2']
                frames.append(dict(epoch_ns=g["epoch_ns"], preset=len(presets), T_world_camera=t.tolist(),
                                   reset=i==0, source_frame=g["observations"][0]["frame_id"]))
            cfg += ['', 'SEQUENCE "fixed-pose measure"', '--sequenceframes 24', '--sequenceaverages 16',
                    '--sequenceresetframes 4', '', 'SEQUENCE "diagnostics"', '--sequenceframes 5',
                    '--sequenceaverages 1','--sequenceresetframes 0','--saveImageBuffer -1','--saveImage "guide.png"']
            write(folder/"cameras.json", presets)
            config=folder/"sequence.cfg"
            config.write_bytes(("\n".join(cfg)+"\n").encode())
            image=render(xyz,colors,t,k*np.array([[1/6,1/6,1/6],[1/6,1/6,1/6],[1,1,1]]),(320,180))
            Image.fromarray(image).save(folder/"cpu.png")
            manifest = dict(snapshot_id=item["snapshot_id"], cutoff_ns=item["observation_cutoff_ns"], view=mode,
                            output_size=wh, K=k.tolist(), frames=frames, cpu_reference="cpu.png",
                            scene=[dict(path=p.relative_to(web.resolve()).as_posix(),sha256=sha(p)) for p in scene_files],
                            preset_sha256=sha(folder/"cameras.json"), config_sha256=sha(config),
                            status="prepared", reset_strategy="fresh viewer process per snapshot and camera cut")
            # Manifest paths anchored at supplied web/out roots; each arm gets a separate working directory.
            for arm in ["native","rr"]:
                arm_dir=folder/arm
                arm_dir.mkdir()
                shutil.copyfile(config, arm_dir/"sequence.cfg")
                shutil.copyfile(folder/"cameras.json", arm_dir/"cameras.json")
                args=["--benchmark","1","--headless","1","--forcegpu","0","--size","1920","1080",
                      "--pipeline","2","--maxShDegree","0","--rtxSortStrategy","0","--dlssEnable",str(int(arm=="rr")),
                      "--sequencefile","sequence.cfg"]
                write(arm_dir/"launch.json", dict(args=args, append_scene_paths_from_web_root=manifest["scene"],
                                                  expected_captures=[f"p{i}_main.png" for i in range(len(frames))]))
            write(folder/"shot.json",manifest)
            rows.append(dict(folder=folder.name,positions=len(frames),snapshot_id=item["snapshot_id"],view=mode))
    write(out/"plan.json",dict(format="diy-f-plan/2", shots=rows, viewer_file=bool(viewer and viewer.is_file()),
                viewer_sha256=sha(viewer) if viewer and viewer.is_file() else None,
                compiler_on_path=bool(shutil.which("cl") or shutil.which("c++")), cmake_on_path=bool(shutil.which("cmake")),
                sdk_configured=bool(os.getenv("VULKAN_SDK") and Path(os.environ["VULKAN_SDK"]).is_dir()),
                ngx_d_runtime_beside_viewer=bool(viewer and (viewer.parent/"nvngx_dlssd.dll").is_file()),
                hardware_feature_check="pending", independent_sr="unsupported", independent_dlaa="unsupported"))
    shutil.copyfile(HERE.parent/"record-template.csv",out/"record.csv")
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ["build","web","out"]:
        p.add_argument(key,type=Path)
    p.add_argument("--capture",type=Path)
    p.add_argument("--wasm",type=Path,help="also project independently decoded SPZ onto each D camera")
    p.add_argument("--viewer",type=Path,help="optional file to hash; never launched")
    a=p.parse_args()
    require(read(a.build/"index.json")==read(a.web/"index.json"),"build/web index differs")
    a.out.mkdir(parents=True,exist_ok=False)
    axes=witnesses()
    dots=render(np.array(axes["xyz"]),np.array(axes["rgb"]),axes["T_world_camera"],axes["K"],(97,65))
    Image.fromarray(dots).resize((388,260),Image.Resampling.NEAREST).save(a.out/"axes.png")
    if a.wasm:
        require(sha(a.wasm)==WASM,"unexpected Niantic decoder")
    rows=d_views(a.build,a.web,a.out,a.wasm)
    result=dict(axes=axes,views=rows)
    if (a.build/"trajectory.json").is_file():
        result["shots"]=sequence(a.build,a.web,a.out,a.viewer)
    if a.capture:
        result["known_point"]=known_point(a.capture,read(a.build/"trajectory.json"))
    write(a.out/"projection.json",result)
    print(f"{len(rows)} views; {sum(r['supported_mismatch_pixels'] for r in rows)} supported-pixel mismatches")
    require(all(r["supported_mismatch_pixels"]==0 for r in rows), "supported reference pixels differ")


if __name__=="__main__":
    main()
