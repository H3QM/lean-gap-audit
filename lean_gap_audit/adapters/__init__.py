"""Input adapters for manifests and read-only documentation inspection."""

from __future__ import annotations

from lean_gap_audit.adapters.json_manifest import ManifestData, ManifestItem, load_manifest
from lean_gap_audit.adapters.markdown_docs import DocInventory, scan_markdown_docs

__all__ = [
    "DocInventory",
    "ManifestData",
    "ManifestItem",
    "load_manifest",
    "scan_markdown_docs",
]
