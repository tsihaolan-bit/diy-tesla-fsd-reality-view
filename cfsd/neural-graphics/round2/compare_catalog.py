"""Join E's actual --inspect output to D's snapshots and B's original exposures."""
import argparse
import hashlib
from pathlib import Path
import numpy as np
from PIL import Image
from verify_scene import child, read, require, sha, write


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("catalog","build","capture","output"):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    index=read(a.build/"index.json")
    scene,=read(a.catalog)["scenes"]
    require(scene["scene_id"]==index["scene_id"],"scene mismatch")
    frames={r["frame_id"]:r for r in read(a.capture/"capture.json")["frames"]}
    rows=[]
    require(len(scene["snapshots"])==len(index["snapshots"]),"different snapshot count")
    for es,entry in zip(scene["snapshots"],index["snapshots"]):
        folder=child(a.build,entry["path"])
        d=read(folder/"source.json")
        require(es["snapshot_id"]==d["snapshot_id"] and es["observed"]["ns"]==d["observed_until_ns"]
                and es["observed"]["clock_domain"]==d["clock_domain"],"snapshot association mismatch")
        require({(f["frame_id"],f["camera_id"],f["captured"]["ns"]) for f in es["source_frames"]}==
                {(f["frame_id"],f["camera_id"],f["rgb_ns"]) for f in d["source_frames"]},"history mismatch")
        require(set(es["layers"]["geometry"]["masks"])==set(d["views"]),"view masks mismatch")
        exposed={v["camera_id"]:v for v in es["cameras"]}
        equal={}
        for orig in d["originals"]:
            cid=orig["camera_id"]
            if not orig["available"]:
                require(cid not in exposed or exposed[cid]["media"]["status"]!="available","E promoted missing exposure")
                if cid=="front":
                    require(es["front"] is None,"E filled missing front")
                equal[cid]=None
                continue
            actual=exposed[cid]
            b=frames[orig["frame_id"]]
            require(actual["frame_id"]==b["frame_id"] and actual["captured"]["ns"]==b["timestamp_ns"]==orig["timestamp_ns"],
                    "camera exposure mismatch")
            bp,dp=child(a.capture,b["rgb_path"]),child(folder,orig["path"])
            with Image.open(bp) as bi, Image.open(dp) as di:
                px=np.asarray(bi.convert("RGB"))
                require(np.array_equal(px,np.asarray(di.convert("RGB"))),"original RGB mismatch")
            equal[cid]=dict(frame_id=b["frame_id"], capture_ns=b["timestamp_ns"], b_file_sha256=sha(bp),
                            d_file_sha256=sha(dp), shared_rgb_sha256=hashlib.sha256(px.tobytes()).hexdigest())
        rows.append(dict(snapshot=es["snapshot_id"],cutoff=entry["observation_cutoff_ns"],originals=equal))
    write(a.output,dict(e_catalog_sha256=sha(a.catalog), d_index_sha256=sha(a.build/"index.json"),
                        b_manifest_sha256=sha(a.capture/"SHA256SUMS"), snapshots=rows))
    print("PASS E/D/B joined",len(rows),"snapshots")


if __name__=="__main__":
    main()
