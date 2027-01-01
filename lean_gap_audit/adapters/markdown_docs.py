"""Read-only Markdown and Lean Blueprint declaration reference helper."""

from __future__ import annotations

from dataclasses import dataclass
import pathlib
import re
from typing import List, Set

from lean_gap_audit.scanner import SKIP_DIRS

_BLUEPRINT_LEAN_RE = re.compile(r"\\lean\{([^}]+)\}")
_MD_DECL_REF_RE = re.compile(
    r"`([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+)`"
)


@dataclass(frozen=True)
class DocInventory:
    markdown_files: List[str]
    tex_files: List[str]
    blueprint_lean_refs: List[str]
    markdown_qualified_refs: List[str]


def scan_markdown_docs(repo_root: pathlib.Path) -> DocInventory:
    """Scan read-only Markdown and TeX files for Lean Blueprint or qualified refs."""
    root = repo_root.resolve()
    md_files: List[str] = []
    tex_files: List[str] = []
    bp_refs: Set[str] = set()
    md_refs: Set[str] = set()

    for path in sorted(root.rglob("*"), key=lambda p: p.as_posix()):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(root).parts
        if any(part in SKIP_DIRS for part in rel_parts):
            continue
        suffix = path.suffix.lower()
        rel = path.relative_to(root).as_posix()
        if suffix == ".md":
            md_files.append(rel)
            txt = path.read_text(encoding="utf-8", errors="replace")
            for m in _BLUEPRINT_LEAN_RE.finditer(txt):
                for tok in m.group(1).split(","):
                    cleaned = tok.strip()
                    if cleaned:
                        bp_refs.add(cleaned)
            for m in _MD_DECL_REF_RE.finditer(txt):
                md_refs.add(m.group(1))
        elif suffix == ".tex":
            tex_files.append(rel)
            txt = path.read_text(encoding="utf-8", errors="replace")
            for m in _BLUEPRINT_LEAN_RE.finditer(txt):
                for tok in m.group(1).split(","):
                    cleaned = tok.strip()
                    if cleaned:
                        bp_refs.add(cleaned)

    return DocInventory(
        markdown_files=sorted(md_files),
        tex_files=sorted(tex_files),
        blueprint_lean_refs=sorted(bp_refs),
        markdown_qualified_refs=sorted(md_refs),
    )
