"""Module entry point for `python3 -m lean_gap_audit`."""

from __future__ import annotations

from lean_gap_audit.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
