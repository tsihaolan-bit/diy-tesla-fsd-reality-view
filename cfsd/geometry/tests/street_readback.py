"""Execute the pinned upstream CPU reader and verify its pose and decoded image conventions."""

import argparse
import csv
from pathlib import Path
import numpy as np
from PIL import Image
from cfsd.geometry.inputs import read, write
from cfsd.geometry.session import digest


def verify(scene, name, conditions, output):
    from streetnvs.data import load_sample
    import cv2

    meta = read(conditions / "condition.json")
    camera = read(conditions / "camera_data.json")["0"]
    refs = [r["loader_id"] for r in meta["references"]]
    w, h = meta["size"]
    with (conditions / "metadata_cond.csv").open() as file:
        row = next(csv.DictReader(file))
    assert not row["video"] and row["cond_reference_image"] == "anchor.png"
    n = len(meta["frame_times_ns"])
    sample, _ = load_sample(
        conditions,
        scene="0",
        camera="diy_novel",
        refs=refs,
        num_frames=n,
        width=w,
        height=h,
    )
    np.testing.assert_array_equal(
        sample["input_image"], Image.open(conditions / "anchor.png").resize((w, h))
    )
    c = camera["diy_novel"]
    poses = np.array(c["c2w_per_frame"])
    scaled = poses.copy()
    scaled[:, :3, 3] *= 0.1
    np.testing.assert_allclose(
        sample["camera_w2cs"].numpy(),
        np.linalg.inv(np.linalg.inv(scaled[0]) @ scaled),
        atol=2e-5,
    )
    k = np.array(c["intrinsics"])
    np.testing.assert_allclose(
        [
            sample["camera_Ks"][0, 0, 0],
            sample["camera_Ks"][0, 1, 1],
            sample["camera_Ks"][0, 0, 2],
            sample["camera_Ks"][0, 1, 2],
        ],
        [k[0, 0] / w, k[1, 1] / h, k[0, 2] / w, k[1, 2] / h],
        atol=1e-6,
    )
    for i, ref in enumerate(meta["references"]):
        assert int(ref["timestamp_ns"]) <= int(meta["cutoff_ns"])
        refcam = camera[ref["loader_id"]]
        rk = np.array(refcam["intrinsics"])
        normalized_k = rk.copy()
        normalized_k[0] /= refcam["image_width"]
        normalized_k[1] /= refcam["image_height"]
        np.testing.assert_allclose(
            sample["camref_images_Ks"][i, :3, :3], normalized_k, atol=1e-6
        )
        originals = read(scene / "build" / name / "source.json")["originals"]
        original = next(o for o in originals if o["frame_id"] == ref["frame_id"])
        with Image.open(scene / "build" / name / original["path"]) as im:
            np.testing.assert_array_equal(
                sample["camref_images"][i],
                im.convert("RGB").resize((w, h), Image.Resampling.BILINEAR),
            )
        raw = refcam["c2w_per_frame"][0]
        rc = np.array(raw)
        rc[:3, 3] *= 0.1
        np.testing.assert_allclose(
            sample["camref_images_w2cs"][i].numpy(),
            np.linalg.inv(np.linalg.inv(scaled[0]) @ rc),
            atol=2e-5,
        )
    bundle = scene / "build" / name / "bundle/static.npz"
    with np.load(bundle) as cloud:
        xyz = cloud["xyz"].astype(float)
    with np.load(conditions / "metric.npz") as m:
        zs = m["depth_m"]
        mask = m["support"]
    witnesses = []
    d = read(conditions / "depth_normalization.json")
    assert d["normalization_mode"] == "per_sequence"
    np.testing.assert_allclose(
        [d["depth_min"], d["depth_max"]], [zs[mask].min(), zs[mask].max()]
    )
    assert (d["scale"], d["offset"]) == (
        meta["depth_video"]["scale"],
        meta["depth_video"]["offset"],
    )
    for i in range(n):
        extent = poses[i]
        opt = (xyz - extent[:3, 3]) @ extent[:3, :3]
        opt = opt[opt[:, 2] > 0]
        uv = opt @ k.T
        uv = uv[:, :2] / uv[:, 2, None]
        ij = np.floor(uv + 0.5).astype(int)
        ok = ((ij >= 0) & (ij < [w, h])).all(1)
        ij = ij[ok]
        z = opt[ok, 2]
        pixel = ij[:, 1] * w + ij[:, 0]
        nearest = np.full(w * h, np.inf)
        np.minimum.at(nearest, pixel, z)
        nearest[~np.isfinite(nearest)] = 0
        nearest = nearest.reshape(h, w)
        np.testing.assert_allclose(nearest, zs[i], atol=1e-5)
        np.testing.assert_array_equal(
            np.asarray(sample["cond_video_mask"][i])[:, :, 0], (~mask[i]) * 255
        )
        norm = np.clip((zs[i] - d["offset"]) / d["scale"], 0, 1)
        jet = cv2.applyColorMap((norm * 255).astype(np.uint8), cv2.COLORMAP_JET)[
            :, :, ::-1
        ].copy()
        jet[~mask[i]] = 0
        np.testing.assert_array_equal(jet, np.array(sample["cond_depth_video"][i]))
        if i in (0, n // 2, n - 1):
            counts = np.bincount(pixel, minlength=w * h)
            j = int(np.argmax(counts))
            u, v = j % w, j // w
            depths = z[pixel == j]
            witnesses.append(
                dict(
                    frame=i,
                    uv=[u, v],
                    colliding_points=len(depths),
                    near_m=float(depths.min()),
                    far_m=float(depths.max()),
                    saved_m=float(zs[i, v, u]),
                    visible_pixels=int(mask[i].sum()),
                )
            )
    write(
        output,
        dict(
            loader="streetnvs.data.load_sample",
            frames=n,
            reference_ids=refs,
            shapes={
                k: list(sample[k].shape)
                for k in (
                    "camera_w2cs",
                    "camera_Ks",
                    "camref_images_w2cs",
                    "camref_images_Ks",
                )
            },
            known_rays=witnesses,
            target_video=False,
            depth_and_support_frames_verified=n,
            cutoff_ns=meta["cutoff_ns"],
            input_hashes={
                p.name: digest(p) for p in sorted(conditions.iterdir()) if p.is_file()
            },
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scene", type=Path)
    p.add_argument("snapshot")
    p.add_argument("conditions", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    verify(a.scene, a.snapshot, a.conditions, a.output)
