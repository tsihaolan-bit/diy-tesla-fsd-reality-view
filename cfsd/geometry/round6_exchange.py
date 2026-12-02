"""Package first, middle and last live geometry and their camera bindings."""

import argparse
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from .inputs import read
from .session import digest


def package(run, output, notice):
    live = run / "live"
    rows = read(live / "web/index.json")["snapshots"]
    manifests = {}
    for line in (run / "feed/receipts.jsonl").read_text().splitlines():
        receipt = json.loads(line)
        chunk = run / "feed" / receipt["path"]
        assert digest(chunk) == receipt["chunk_sha256"]
        manifest = read(chunk)
        if manifest["d_geometry_packet"]:
            packet = chunk.parent / manifest["d_geometry_packet"]
            assert digest(packet) == manifest["assets_sha256"][packet.name]
            manifests[read(packet)["sequence"]] = packet
    with ZipFile(output, "x") as z:

        def put(name, data):
            z.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED, compresslevel=6)

        put("NOTICE.txt", notice.read_bytes())
        mid = (
            int(rows[0]["observation_cutoff_ns"])
            + int(rows[-1]["observation_cutoff_ns"])
        ) // 2
        middle = min(rows, key=lambda r: abs(int(r["observation_cutoff_ns"]) - mid))
        for key in dict.fromkeys(r["path"] for r in (rows[0], middle, rows[-1])):
            name = key
            base = live / "build" / name
            packet = manifests[int(name[1:])]
            for file in ["static.ply", "source.json"]:
                put(name + "/" + file, (base / file).read_bytes())
            put(name + "/packet.json", packet.read_bytes())
            put(name + "/static.spz", (live / "web" / name / "static.spz").read_bytes())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("run", "output", "notice"):
        p.add_argument(k, type=Path)
    a = p.parse_args()
    package(**vars(a))
