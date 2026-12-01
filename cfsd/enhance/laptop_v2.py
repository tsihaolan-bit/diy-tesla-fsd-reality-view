"""Round 2 entry: local preflight by default; no torch import or device queries."""
from .laptop import main

if __name__ == "__main__":
    main(preflight_default=True)
