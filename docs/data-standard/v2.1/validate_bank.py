"""Standalone entry point for the packaged 2.1 contract validator."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "apps" / "api"))

from app.modules.admin.bank_contract.validator import main

if __name__ == "__main__":
    raise SystemExit(main())
