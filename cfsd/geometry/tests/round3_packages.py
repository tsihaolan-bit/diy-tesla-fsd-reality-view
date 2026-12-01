"""Seal a completed streaming output and verify its original-photo links with E's reader."""

import argparse
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from cfsd.geometry.inputs import read, write


def package(scene, rig, prefix):
    from cfsd.viewer.catalog import Library

    replay = Library(d_export=scene, b_capture=rig).scenes[0]
    source = read(rig / "observations.json")
    archive = prefix.with_suffix(".zip")
    manifest = prefix.with_suffix(".sha256")
    with ZipFile(archive, "w") as z, manifest.open("w") as files:
        for path in sorted(scene.rglob("*")):
            if path.is_file():
                name = path.relative_to(scene).as_posix()
                data = path.read_bytes()
                z.writestr(
                    ZipInfo(name, (1980, 1, 1, 0, 0, 0)),
                    data,
                    compress_type=ZIP_DEFLATED,
                )
                print(sha256(data).hexdigest(), name, sep="  ", file=files)

    def digest(f):
        return sha256(f.read_bytes()).hexdigest()

    sr = replay["sensor_replay"]
    assert sr["input_sha256"] == source["input_sha256"]
    mapping = read(scene / "web/trajectory.json")["groups"]
    for tick in mapping:
        for row in tick["originals"]:
            assert digest(scene / "web" / row["path"]) == row["sha256"]
    return dict(
        rig_input_sha256=source["input_sha256"],
        rig_observations_sha256=digest(rig / "observations.json"),
        rig_manifest_sha256=digest(rig / "SHA256SUMS"),
        web_index_sha256=digest(scene / "web/index.json"),
        archive_sha256=digest(archive),
        files_sha256=digest(manifest),
        geometry_snapshots=len(replay["snapshots"]),
        originals=len(sr["originals"]),
        ticks=len(sr["ticks"]),
        verified_d_originals=len(mapping),
        source=source["source"],
        clock_domain=source["clock_domain"],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("scene", "rig", "output_prefix"):
        p.add_argument(key, type=Path)
    a = p.parse_args()
    write(
        a.output_prefix.with_suffix(".json"), package(a.scene, a.rig, a.output_prefix)
    )
