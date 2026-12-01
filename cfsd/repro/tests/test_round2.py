import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cfsd.repro.__main__ import write_json
from cfsd.repro.offline import digest, verify
from cfsd.repro.sensor_replay import check_record


class Round2IntegrityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_record_checks_every_byte_and_file_membership(self):
        original = self.root / "frame"
        original.write_bytes(b"first")
        sums = self.root / "SHA256SUMS"
        sums.write_text(f"{digest(original)}  frame\n")
        expected = digest(sums)
        self.assertEqual(list(check_record(self.root, expected)), ["frame"])
        original.write_bytes(b"other")
        with self.assertRaisesRegex(ValueError, "digest failure: frame"):
            check_record(self.root, expected)
        original.write_bytes(b"first")
        (self.root / "truth").write_bytes(b"evaluation only")
        with self.assertRaisesRegex(ValueError, "file list differs"):
            check_record(self.root, expected)

    def test_verify_reports_required_file_name(self):
        lock = self.root / "lock.json"
        write_json(lock, {"versions": {}, "files": {}})
        (self.root / "web").mkdir()
        write_json(self.root / "package_manifest.json", {
            "schema_version": 1, "vendor_lock_sha256": digest(lock),
            "files": {"synth/static.spz": hashlib.sha256(b"splats").hexdigest()},
        })
        with patch("cfsd.repro.offline.LOCK_PATH", lock):
            self.assertEqual(verify(self.root)["missing"], ["synth/static.spz"])

    def test_package_inventory_cannot_override_dependency_lock(self):
        lock = self.root / "lock.json"
        path = self.root / "web/vendor/three/module.js"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"modified")
        write_json(lock, {"versions": {"three": "0.180.0"}, "files": {
            "https://cdn.jsdelivr.net/npm/three@0.180.0/module.js": {
                "sha256": hashlib.sha256(b"locked").hexdigest(),
            },
        }})
        write_json(self.root / "package_manifest.json", {
            "schema_version": 1, "vendor_lock_sha256": digest(lock),
            "files": {"vendor/three/module.js": digest(path)},
        })
        with patch("cfsd.repro.offline.LOCK_PATH", lock):
            self.assertEqual(verify(self.root)["hash_mismatches"], ["vendor/three/module.js"])
