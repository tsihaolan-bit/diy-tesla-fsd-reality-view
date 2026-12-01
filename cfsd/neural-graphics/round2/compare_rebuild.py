"""Compare portable payloads of a rebuilt D web export with the actual published bytes."""
import argparse
import gzip
import hashlib
from pathlib import Path
from verify_scene import child, read, require, sha, write


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ["published","rebuilt","output"]:
        p.add_argument(name,type=Path)
    a=p.parse_args()
    index=read(a.published/"index.json")
    require(index==read(a.rebuilt/"index.json"), "different retained snapshot timeline")
    rows=[]
    for entry in index["snapshots"]:
        folder=entry["path"]
        tl=read(child(a.published,folder)/"timeline.json")
        require(tl==read(child(a.rebuilt,folder)/"timeline.json"),"different scene metadata")
        for name in [tl["static"],tl["frames"][0]["objects"]]:
            pair=[child(root,folder+"/"+name) for root in (a.published,a.rebuilt)]
            x,y=[p.read_bytes() for p in pair]
            hx,hy=[hashlib.sha256(gzip.decompress(v)).hexdigest() for v in (x,y)]
            rows.append(dict(file=folder+"/"+name,published_sha256=sha(pair[0]),rebuilt_sha256=sha(pair[1]),
                             published_payload=hx,rebuilt_payload=hy,same_payload=hx==hy,
                             differs_only_gzip_os=x[:9]==y[:9] and x[10:]==y[10:] and x[9]!=y[9]))
    write(a.output,rows)
    print("Equal uncompressed NGSP payloads:",sum(r["same_payload"] for r in rows),"/",len(rows))
    require(all(r["same_payload"] for r in rows),"portable payload mismatch")
