#!/usr/bin/env python3
"""Validate audit_report_v1.schema.json syntax, Draft 2020-12 structure, and $ref integrity."""

from __future__ import annotations

import json
import pathlib
import sys
from typing import Any, List, Tuple


SCHEMA_PATH = (
    pathlib.Path(__file__).resolve().parent.parent
    / "lean_gap_audit"
    / "schemas"
    / "audit_report_v1.schema.json"
)


def _collect_refs(node: Any, path: str = "#") -> List[Tuple[str, str]]:
    refs: List[Tuple[str, str]] = []
    if isinstance(node, dict):
        if "$ref" in node and isinstance(node["$ref"], str):
            refs.append((path, node["$ref"]))
        for k, v in node.items():
            refs.extend(_collect_refs(v, f"{path}/{k}"))
    elif isinstance(node, list):
        for idx, item in enumerate(node):
            refs.extend(_collect_refs(item, f"{path}[{idx}]"))
    return refs


def _resolve_local_pointer(root: dict[str, Any], ref: str) -> Any:
    if not ref.startswith("#/"):
        raise ValueError(f"Unsupported non-local $ref: {ref}")
    current: Any = root
    for token in ref[2:].split("/"):
        token = token.replace("~1", "/").replace("~0", "~")
        if not isinstance(current, dict) or token not in current:
            raise KeyError(f"Unresolvable JSON pointer: {ref}")
        current = current[token]
    return current


def validate_schema(schema_path: pathlib.Path = SCHEMA_PATH) -> None:
    raw = schema_path.read_bytes()
    non_ascii = [b for b in raw if b > 127]
    if non_ascii:
        raise ValueError(f"Schema contains {len(non_ascii)} non-ASCII bytes")

    schema = json.loads(raw.decode("ascii"))
    if not isinstance(schema, dict):
        raise ValueError("Top-level schema must be a JSON object")

    expected_meta = "https://json-schema.org/draft/2020-12/schema"
    if schema.get("$schema") != expected_meta:
        raise ValueError(f"$schema must be {expected_meta!r}")
    if not isinstance(schema.get("$id"), str) or not schema["$id"]:
        raise ValueError("$id must be a non-empty string")
    if schema.get("type") != "object":
        raise ValueError("Top-level type must be 'object'")
    if schema.get("additionalProperties") is not False:
        raise ValueError("Top-level additionalProperties must be false")

    required = schema.get("required", [])
    props = schema.get("properties", {})
    for key in [
        "schema_version",
        "tool_version",
        "source_snapshot",
        "metrics",
        "risk_level",
        "ci_gate",
        "non_goals",
    ]:
        if key not in required or key not in props:
            raise ValueError(f"Missing required top-level property: {key}")

    refs = _collect_refs(schema)
    for loc, ref in refs:
        _resolve_local_pointer(schema, ref)

    used_jsonschema = False
    try:
        import jsonschema  # type: ignore

        jsonschema.Draft202012Validator.check_schema(schema)
        used_jsonschema = True
    except ImportError:
        pass

    print(
        f"OK: {schema_path.name} valid JSON Draft 2020-12 "
        f"(refs_checked={len(refs)}, jsonschema_lib={used_jsonschema})"
    )


if __name__ == "__main__":
    try:
        validate_schema()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
