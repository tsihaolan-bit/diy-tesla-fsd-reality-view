"""Copy a B v2 capture into a new directory with release JSON line endings, then verify the entire manifest."""
import argparse
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("expected", help="published SHA256 of SHA256SUMS")
    a = p.parse_args()
    if a.out.exists() or a.out.resolve().is_relative_to(a.source.resolve()):
        p.error("Use a new output directory outside the input")
    with TemporaryDirectory(dir=a.out.parent) as tmp:
        root = Path(tmp) / "capture"
        entries = []
        for file in sorted(a.source.rglob("*"), key=lambda x: x.relative_to(a.source).as_posix()):
            if not file.is_file() or file == a.source / "SHA256SUMS":
                continue
            relative = file.relative_to(a.source)
            data = file.read_bytes()
            if file.suffix == ".json":
                data = data.replace(b"\r\n", b"\n")
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            entries.append(f"{hashlib.sha256(data).hexdigest()}  {relative.as_posix()}\n")
        manifest = "".join(entries).encode()
        digest = hashlib.sha256(manifest).hexdigest()
        if digest != a.expected:
            p.error(f"manifest differs: {digest}")
        (root / "SHA256SUMS").write_bytes(manifest)
        root.rename(a.out)
        print("PASS", len(entries), "files", digest)


if __name__ == "__main__":
    main()
