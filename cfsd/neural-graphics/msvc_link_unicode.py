"""Preserve Unicode paths in Ninja's response files when invoking Microsoft's linker."""
import codecs
import subprocess
import sys
from pathlib import Path

for value in sys.argv[1:]:
    if value.startswith("@"):
        path = Path(value[1:])
        data = path.read_bytes()
        if not data.startswith((codecs.BOM_UTF8, codecs.BOM_UTF16_LE)) and not data.isascii():
            path.write_bytes(codecs.BOM_UTF16_LE + data.decode("utf-8").encode("utf-16-le"))
raise SystemExit(subprocess.call(sys.argv[1:]))
