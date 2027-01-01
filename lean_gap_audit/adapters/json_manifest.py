"""JSON manifest loader and validator for manifest-mode auditing."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import pathlib
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class ManifestItem:
    id: str
    claim: str
    paper_id: Optional[str] = None
    lean_file: Optional[str] = None
    lean_decl: Optional[str] = None
    witness_decl: Optional[str] = None
    references: List[str] = field(default_factory=list)
    expected_domain_terms: List[str] = field(default_factory=list)
    disallowed_narrowing_terms: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class ManifestData:
    cataloged_papers: Optional[int]
    cataloged_pages: Optional[int]
    formalized_papers: Optional[int]
    formalized_pages: Optional[int]
    retracted_ids: List[str]
    items: List[ManifestItem]
    repo_label: Optional[str] = None
    repo_url: Optional[str] = None
    commit_sha: Optional[str] = None
    upstream_disclaimer: Optional[str] = None


def _opt_nonneg_int(data: Dict[str, Any], key: str) -> Optional[int]:
    val = data.get(key)
    if val is None:
        return None
    if isinstance(val, bool) or not isinstance(val, int) or val < 0:
        raise ValueError(f"Manifest field '{key}' must be a non-negative integer or null")
    return val


def _opt_str(data: Dict[str, Any], key: str) -> Optional[str]:
    val = data.get(key)
    if val is None:
        return None
    if not isinstance(val, str):
        raise ValueError(f"Manifest field '{key}' must be a string or null")
    return val


def _str_list(data: Dict[str, Any], key: str) -> List[str]:
    val = data.get(key, [])
    if val is None:
        return []
    if not isinstance(val, list) or not all(isinstance(x, str) for x in val):
        raise ValueError(f"Manifest field '{key}' must be a list of strings")
    return list(val)


def load_manifest(path: pathlib.Path) -> ManifestData:
    """Load and validate a user-supplied JSON audit manifest."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Manifest root must be a JSON object")

    cataloged_papers = _opt_nonneg_int(raw, "cataloged_papers")
    cataloged_pages = _opt_nonneg_int(raw, "cataloged_pages")
    formalized_papers = _opt_nonneg_int(raw, "formalized_papers")
    formalized_pages = _opt_nonneg_int(raw, "formalized_pages")
    retracted_ids = sorted(set(_str_list(raw, "retracted_ids")))

    raw_items = raw.get("items", [])
    if not isinstance(raw_items, list):
        raise ValueError("Manifest field 'items' must be a list")

    items: List[ManifestItem] = []
    seen_ids = set()
    for idx, entry in enumerate(raw_items):
        if not isinstance(entry, dict):
            raise ValueError(f"Manifest item at index {idx} must be an object")
        item_id = entry.get("id")
        if not isinstance(item_id, str) or not item_id.strip():
            raise ValueError(f"Manifest item at index {idx} requires non-empty string 'id'")
        if item_id in seen_ids:
            raise ValueError(f"Duplicate manifest item id: {item_id!r}")
        seen_ids.add(item_id)

        claim = entry.get("claim", "")
        if not isinstance(claim, str):
            raise ValueError(f"Manifest item {item_id!r} field 'claim' must be a string")

        items.append(
            ManifestItem(
                id=item_id,
                claim=claim,
                paper_id=_opt_str(entry, "paper_id"),
                lean_file=_opt_str(entry, "lean_file"),
                lean_decl=_opt_str(entry, "lean_decl"),
                witness_decl=_opt_str(entry, "witness_decl"),
                references=_str_list(entry, "references"),
                expected_domain_terms=_str_list(entry, "expected_domain_terms"),
                disallowed_narrowing_terms=_str_list(entry, "disallowed_narrowing_terms"),
            )
        )

    return ManifestData(
        cataloged_papers=cataloged_papers,
        cataloged_pages=cataloged_pages,
        formalized_papers=formalized_papers,
        formalized_pages=formalized_pages,
        retracted_ids=retracted_ids,
        items=items,
        repo_label=_opt_str(raw, "repo_label"),
        repo_url=_opt_str(raw, "repo_url"),
        commit_sha=_opt_str(raw, "commit_sha"),
        upstream_disclaimer=_opt_str(raw, "upstream_disclaimer"),
    )
