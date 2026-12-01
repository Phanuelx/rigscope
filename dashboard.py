#!/usr/bin/env python3
"""Entry point kept for existing systemd units and muscle memory.

The application lives in the rigscope package; `python -m rigscope` is the
canonical way to run it.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rigscope.app import main

if __name__ == "__main__":
    sys.exit(main())
