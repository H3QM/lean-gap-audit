"""Metrics computation, risk classification, axioms log parsing, and Schema validator."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import pathlib
import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from lean_gap_audit import __version__
from lean_gap_audit.adapters.json_manifest import ManifestData, ManifestItem
from lean_gap_audit.scanner import (
    ALL_HYGIENE_TOKENS,
    DeclInfo,
    RepoScanResult,
    TAINT_CATEGORIES,
    compute_downstream_modules,
    scan_repository,
)

SCHEMA_VERSION = "1.0.0"

SCHEMA_PATH = (
    pathlib.Path(__file__).resolve().parent / "schemas" / "audit_report_v1.schema.json"
)

STANDARD_LEAN_AXIOMS = frozenset({"propext", "Classical.choice", "Quot.sound"})

TRUST_BOUNDARY_TOKENS = frozenset(
    {
        "native_decide",
        "unsafe",
        "implemented_by",
        "extern",
        "csimp",
        "partial def",
        "opaque",
        "Lean.ofReduceBool",
        "Lean.trustCompiler",
    }
)

INCOMPLETE_PROOF_TOKENS = frozenset({"sorry", "sorryAx", "admit"})

RISK_RANK: Dict[str, int] = {
    "LOW": 0,
    "MODERATE": 1,
    "HIGH": 2,
    "CRITICAL": 3,
}

NON_GOALS: List[str] = [
    "No Lean kernel replay or type-checking; does not replace lake env lean, lean4checker, nanoda, or leanprover/comparator.",
    "No informal mathematical adjudication of prose proofs in PDFs.",
    "No black-box LLM API calls or probabilistic equivalence guessing; all checks are deterministic and offline.",
    "No domain-specific mathematical conjecture or physical theory bindings.",
]

_AXIOMS_DEPENDS_RE = re.compile(
    r"^\s*'?([A-Za-z0-9_.\u00ab\u00bb']+)'?\s+depends\s+on\s+axioms:\s*\[([^\]]*)\]"
)
_AXIOMS_NONE_RE = re.compile(
    r"^\s*'?([A-Za-z0-9_.\u00ab\u00bb']+)'?\s+does\s+not\s+depend\s+on\s+any\s+axioms"
)

_BROAD_CLAIM_RE = re.compile(
    r"\b(?:all|every|arbitrary|general|any|real|reals|complex|infinite|unbounded)\b",
    re.IGNORECASE,
)
_NARROW_TYPE_RE = re.compile(r"\b(?:Nat|Fin|Bool|BitVec|ZMod)\b")
_SIDE_HYP_NAME_RE = re.compile(
    r"\b(?:h_small|h_bound|h_finite|h_restricted|h_assume|h_extra|h_narrow|h_special)\b",
    re.IGNORECASE,
)
_INEQ_RE = re.compile(r"<=|>=|<|>")
_TRIVIAL_TRUE_RE = re.compile(r":\s*True\s*$")
_ISO_DATETIME_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$"
)
_COMMIT_SHA_RE = re.compile(r"^[0-9a-fA-F]{40}$")


def load_frozen_schema() -> Dict[str, Any]:
    """Load the bundled Draft 2020-12 JSON Schema."""
    return json.loads(SCHEMA_PATH.read_text(encoding="ascii"))


def _resolve_pointer(root: Dict[str, Any], ref: str) -> Dict[str, Any]:
    if not ref.startswith("#/"):
        raise ValueError(f"Unsupported non-local $ref: {ref}")
    cur: Any = root
    for part in ref[2:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        cur = cur[part]
    if not isinstance(cur, dict):
        raise ValueError(f"$ref {ref} did not resolve to a schema object")
    return cur


def _matches_type(value: Any, expected: str) -> bool:
    if expected == "null":
        return value is None
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "string":
        return isinstance(value, str)
    if expected == "array":
        return isinstance(value, list)
    if expected == "object":
        return isinstance(value, dict)
    return False


def _validate_node(
    instance: Any,
    schema: Dict[str, Any],
    root_schema: Dict[str, Any],
    path: str,
    errors: List[str],
) -> None:
    if "$ref" in schema:
        target = _resolve_pointer(root_schema, schema["$ref"])
        _validate_node(instance, target, root_schema, path, errors)
        return

    if "const" in schema:
        if instance != schema["const"] or type(instance) is not type(schema["const"]):
            errors.append(f"{path}: expected const {schema['const']!r}, got {instance!r}")
            return

    if "enum" in schema:
        if instance not in schema["enum"]:
            errors.append(f"{path}: value {instance!r} not in enum {schema['enum']!r}")
            return

    if "type" in schema:
        type_spec = schema["type"]
        allowed = [type_spec] if isinstance(type_spec, str) else list(type_spec)
        if not any(_matches_type(instance, t) for t in allowed):
            errors.append(f"{path}: expected type {allowed}, got {type(instance).__name__}")
            return

    if instance is None:
        return

    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            errors.append(f"{path}: string shorter than minLength {schema['minLength']}")
        if "pattern" in schema and not re.search(schema["pattern"], instance):
            errors.append(f"{path}: string {instance!r} does not match pattern {schema['pattern']!r}")
        if schema.get("format") == "date-time" and not _ISO_DATETIME_RE.match(instance):
            errors.append(f"{path}: string {instance!r} is not valid ISO-8601 date-time")

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(f"{path}: {instance} < minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append(f"{path}: {instance} > maximum {schema['maximum']}")

    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errors.append(f"{path}: array length {len(instance)} < minItems {schema['minItems']}")
        if schema.get("uniqueItems"):
            seen: List[str] = []
            for item in instance:
                key = json.dumps(item, sort_keys=True)
                if key in seen:
                    errors.append(f"{path}: duplicate item {item!r} violates uniqueItems")
                    break
                seen.append(key)
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for idx, item in enumerate(instance):
                _validate_node(item, item_schema, root_schema, f"{path}[{idx}]", errors)

    if isinstance(instance, dict):
        required = schema.get("required", [])
        for req_key in required:
            if req_key not in instance:
                errors.append(f"{path}: missing required property {req_key!r}")

        props = schema.get("properties", {})
        addl = schema.get("additionalProperties", True)
        for key, val in instance.items():
            if key in props:
                _validate_node(val, props[key], root_schema, f"{path}.{key}", errors)
            elif addl is False:
                errors.append(f"{path}: unexpected additional property {key!r}")
            elif isinstance(addl, dict):
                _validate_node(val, addl, root_schema, f"{path}.{key}", errors)


def validate_report_against_schema(
    report: Dict[str, Any],
    schema: Optional[Dict[str, Any]] = None,
) -> List[str]:
    """Validate a report dict against audit_report_v1.schema.json with zero dependencies."""
    active_schema = schema if schema is not None else load_frozen_schema()
    errors: List[str] = []
    _validate_node(report, active_schema, active_schema, "$", errors)
    return errors


def parse_axioms_log(log_text: str) -> Dict[str, Any]:
    """Parse Lean 4 `#print axioms` output into declarations_checked and non_standard_axioms."""
    declarations_checked = 0
    non_standard: Set[str] = set()

    for line in log_text.splitlines():
        m_dep = _AXIOMS_DEPENDS_RE.match(line)
        if m_dep:
            declarations_checked += 1
            raw_list = m_dep.group(2).strip()
            if raw_list:
                for tok in raw_list.split(","):
                    ax = tok.strip()
                    if ax and ax not in STANDARD_LEAN_AXIOMS:
                        non_standard.add(ax)
            continue
        if _AXIOMS_NONE_RE.match(line):
            declarations_checked += 1

    return {
        "provided": True,
        "declarations_checked": declarations_checked,
        "non_standard_axioms": sorted(non_standard),
    }


def _find_declaration(
    decls: Sequence[DeclInfo],
    lean_decl: Optional[str],
    lean_file: Optional[str],
) -> Optional[DeclInfo]:
    if not lean_decl:
        return None
    candidates = [d for d in decls if d.qualified_name == lean_decl or d.name == lean_decl]
    if lean_file:
        for d in candidates:
            if d.file == lean_file:
                return d
    if candidates:
        return candidates[0]
    return None


def _evaluate_statement_gap_item(
    item: ManifestItem,
    scan: RepoScanResult,
    known_files: Set[str],
) -> Dict[str, Any]:
    has_target = bool(item.lean_file or item.lean_decl)
    if not has_target:
        return {
            "item_id": item.id,
            "target_decl": None,
            "target_file": None,
            "classification": "UNFORMALIZED",
            "checklist_flags": {
                "has_lean_target": False,
                "target_file_exists": False,
                "target_decl_exists": False,
                "narrowed_numeric_domain": False,
                "extra_side_hypotheses": False,
                "missing_expected_domain_term": False,
                "trivial_conclusion_true": False,
            },
            "heuristic_summary_score": 0.0,
            "notes": ["No Lean file or declaration linked in manifest."],
        }

    file_exists = True if not item.lean_file else (item.lean_file in known_files)
    decl_obj = _find_declaration(scan.declarations, item.lean_decl, item.lean_file)
    decl_exists = decl_obj is not None if item.lean_decl else file_exists

    if not file_exists or not decl_exists:
        notes: List[str] = []
        if item.lean_file and not file_exists:
            notes.append(f"Referenced Lean file not found: {item.lean_file}")
        if item.lean_decl and not decl_exists:
            notes.append(f"Referenced Lean declaration not found: {item.lean_decl}")
        return {
            "item_id": item.id,
            "target_decl": item.lean_decl,
            "target_file": item.lean_file,
            "classification": "MISSING_DECL",
            "checklist_flags": {
                "has_lean_target": True,
                "target_file_exists": file_exists,
                "target_decl_exists": decl_exists,
                "narrowed_numeric_domain": False,
                "extra_side_hypotheses": False,
                "missing_expected_domain_term": False,
                "trivial_conclusion_true": False,
            },
            "heuristic_summary_score": 0.0,
            "notes": notes,
        }

    sig = decl_obj.signature if decl_obj is not None else ""
    claim = item.claim or ""

    narrowed_numeric = False
    if _BROAD_CLAIM_RE.search(claim) and _NARROW_TYPE_RE.search(sig):
        if not _NARROW_TYPE_RE.search(claim):
            narrowed_numeric = True
    for term in item.disallowed_narrowing_terms:
        if re.search(rf"\b{re.escape(term)}\b", sig):
            narrowed_numeric = True

    extra_side_hyps = bool(_SIDE_HYP_NAME_RE.search(sig))
    if not extra_side_hyps and not _INEQ_RE.search(claim):
        if len(_INEQ_RE.findall(sig)) >= 2:
            extra_side_hyps = True

    missing_expected = False
    for term in item.expected_domain_terms:
        if not re.search(rf"\b{re.escape(term)}\b", sig):
            missing_expected = True

    trivial_true = bool(_TRIVIAL_TRUE_RE.search(sig)) and bool(claim.strip())

    flags = {
        "has_lean_target": True,
        "target_file_exists": file_exists,
        "target_decl_exists": decl_exists,
        "narrowed_numeric_domain": narrowed_numeric,
        "extra_side_hypotheses": extra_side_hyps,
        "missing_expected_domain_term": missing_expected,
        "trivial_conclusion_true": trivial_true,
    }

    narrowed = any(
        (
            narrowed_numeric,
            extra_side_hyps,
            missing_expected,
            trivial_true,
        )
    )
    classification = "NARROWED_PREMISE" if narrowed else "EXACT_MATCH"
    score = 0.5 if narrowed else 1.0
    notes = []
    if narrowed_numeric:
        notes.append("Lean signature narrows domain types relative to catalog claim.")
    if extra_side_hyps:
        notes.append("Lean signature introduces restrictive side hypotheses.")
    if missing_expected:
        notes.append("Expected domain term from manifest absent in Lean signature.")
    if trivial_true:
        notes.append("Declaration concludes trivial True for non-empty claim.")

    return {
        "item_id": item.id,
        "target_decl": decl_obj.qualified_name if decl_obj is not None else item.lean_decl,
        "target_file": decl_obj.file if decl_obj is not None else item.lean_file,
        "classification": classification,
        "checklist_flags": flags,
        "heuristic_summary_score": score,
        "notes": notes,
    }


def _compute_statement_gap(
    scan: RepoScanResult,
    manifest: Optional[ManifestData],
) -> Dict[str, Any]:
    counts = {
        "EXACT_MATCH": 0,
        "NARROWED_PREMISE": 0,
        "MISSING_DECL": 0,
        "UNFORMALIZED": 0,
    }
    if manifest is None or not manifest.items:
        return {
            "status": "not_declared",
            "counts": counts,
            "items": [],
            "summary_score": None,
            "summary_score_is_heuristic": True,
        }

    known_files = {fs.rel_path for fs in scan.files}
    evaluated_items: List[Dict[str, Any]] = []
    total_score = 0.0
    for item in manifest.items:
        res = _evaluate_statement_gap_item(item, scan, known_files)
        evaluated_items.append(res)
        counts[res["classification"]] += 1
        total_score += float(res["heuristic_summary_score"] or 0.0)

    mean_score = round(total_score / len(evaluated_items), 4)
    return {
        "status": "evaluated",
        "counts": counts,
        "items": evaluated_items,
        "summary_score": mean_score,
        "summary_score_is_heuristic": True,
    }


def _compute_retraction_integrity(
    repo_root: pathlib.Path,
    scan: RepoScanResult,
    manifest: Optional[ManifestData],
) -> Dict[str, Any]:
    retracted_set: Set[str] = set(manifest.retracted_ids) if manifest else set()
    retracted_hits: Set[str] = set()
    retracted_seed_modules: Set[str] = set()
    unresolved_refs: List[Dict[str, str]] = []
    known_files = {fs.rel_path for fs in scan.files}

    # Check manifest items for references to retracted IDs or missing files
    if manifest is not None:
        for item in manifest.items:
            if item.paper_id and item.paper_id in retracted_set:
                retracted_hits.add(item.paper_id)
                if item.lean_file and item.lean_file in scan.file_to_module:
                    retracted_seed_modules.add(scan.file_to_module[item.lean_file])
            for ref in item.references:
                if ref in retracted_set:
                    retracted_hits.add(ref)
                    if item.lean_file and item.lean_file in scan.file_to_module:
                        retracted_seed_modules.add(scan.file_to_module[item.lean_file])
            if item.lean_file and item.lean_file not in known_files:
                unresolved_refs.append(
                    {"source": f"manifest:{item.id}", "reference": item.lean_file}
                )

    # Scan raw .lean files for explicit mentions of any retracted ID
    if retracted_set:
        patterns = {
            rid: re.compile(rf"(?<![A-Za-z0-9_]){re.escape(rid)}(?![A-Za-z0-9_])")
            for rid in sorted(retracted_set)
        }
        for fs in scan.files:
            raw = (repo_root / fs.rel_path).read_text(encoding="utf-8", errors="replace")
            for rid, pat in patterns.items():
                if pat.search(raw):
                    retracted_hits.add(rid)
                    retracted_seed_modules.add(fs.module_name)

    tainted_downstream = compute_downstream_modules(
        sorted(retracted_seed_modules), scan.import_graph
    )
    dangling_dicts = [d.to_dict() for d in scan.dangling_imports]

    has_violations = bool(retracted_hits or dangling_dicts or unresolved_refs)
    if has_violations:
        status = "violations_found"
    elif manifest is not None and (manifest.retracted_ids or manifest.items):
        status = "clean"
    else:
        status = "not_declared"

    return {
        "status": status,
        "retracted_ids_referenced": sorted(retracted_hits),
        "dangling_imports": dangling_dicts,
        "unresolved_references": unresolved_refs,
        "tainted_downstream_modules": tainted_downstream,
    }


def _compute_non_vacuity(
    scan: RepoScanResult,
    manifest: Optional[ManifestData],
) -> Dict[str, Any]:
    proof_set = set(scan.proof_lean_files)
    nc_prefix = 0
    counterexample = 0
    not_prefix = 0
    ne_prefix = 0

    for decl in scan.declarations:
        if decl.file not in proof_set:
            continue
        short_lower = decl.name.lower()
        if short_lower.startswith("nc_"):
            nc_prefix += 1
        if "counterexample" in short_lower:
            counterexample += 1
        if short_lower.startswith("not_"):
            not_prefix += 1
        if short_lower.startswith("ne_"):
            ne_prefix += 1

    pattern_counts = {
        "nc_prefix": nc_prefix,
        "counterexample": counterexample,
        "not_prefix": not_prefix,
        "ne_prefix": ne_prefix,
    }

    if manifest is None:
        return {
            "status": "not_declared",
            "manifest_pairs_declared": 0,
            "manifest_pairs_verified": 0,
            "ratio": None,
            "pattern_witness_counts": pattern_counts,
        }

    declared_pairs = [item for item in manifest.items if item.witness_decl]
    if not declared_pairs:
        return {
            "status": "not_declared",
            "manifest_pairs_declared": 0,
            "manifest_pairs_verified": 0,
            "ratio": None,
            "pattern_witness_counts": pattern_counts,
        }

    verified = 0
    for item in declared_pairs:
        if _find_declaration(scan.declarations, item.witness_decl, item.lean_file) is not None:
            verified += 1
        elif _find_declaration(scan.declarations, item.witness_decl, None) is not None:
            verified += 1

    ratio = round(verified / len(declared_pairs), 4)
    return {
        "status": "declared",
        "manifest_pairs_declared": len(declared_pairs),
        "manifest_pairs_verified": verified,
        "ratio": ratio,
        "pattern_witness_counts": pattern_counts,
    }


def _compute_coverage(
    scan: RepoScanResult,
    manifest: Optional[ManifestData],
) -> Dict[str, Any]:
    proof_count = len(scan.proof_lean_files)
    root_count = len(scan.root_or_config_lean_files)
    total_count = proof_count + root_count

    if manifest is None:
        return {
            "mode": "inferred_repo",
            "proof_lean_files": proof_count,
            "root_or_config_lean_files": root_count,
            "total_lean_files": total_count,
            "theorem_count": scan.theorem_count,
            "cataloged_papers": None,
            "formalized_papers": None,
            "paper_coverage_pct": None,
            "cataloged_pages": None,
            "formalized_pages": None,
            "page_coverage_pct": None,
        }

    paper_pct: Optional[float] = None
    if (
        manifest.cataloged_papers is not None
        and manifest.formalized_papers is not None
        and manifest.cataloged_papers > 0
    ):
        paper_pct = min(
            100.0,
            round((manifest.formalized_papers / manifest.cataloged_papers) * 100.0, 2),
        )

    page_pct: Optional[float] = None
    if (
        manifest.cataloged_pages is not None
        and manifest.formalized_pages is not None
        and manifest.cataloged_pages > 0
    ):
        page_pct = min(
            100.0,
            round((manifest.formalized_pages / manifest.cataloged_pages) * 100.0, 2),
        )

    return {
        "mode": "manifest",
        "proof_lean_files": proof_count,
        "root_or_config_lean_files": root_count,
        "total_lean_files": total_count,
        "theorem_count": scan.theorem_count,
        "cataloged_papers": manifest.cataloged_papers,
        "formalized_papers": manifest.formalized_papers,
        "paper_coverage_pct": paper_pct,
        "cataloged_pages": manifest.cataloged_pages,
        "formalized_pages": manifest.formalized_pages,
        "page_coverage_pct": page_pct,
    }


def _compute_risk_and_gate(
    coverage: Dict[str, Any],
    statement_gap: Dict[str, Any],
    axiom_hygiene: Dict[str, Any],
    retraction: Dict[str, Any],
    fail_on_risk: Optional[str] = None,
) -> Tuple[str, Dict[str, Any]]:
    static_counts: Dict[str, int] = axiom_hygiene["static_counts"]
    failed_checks: List[str] = []
    risk = "LOW"

    def elevate(level: str) -> None:
        nonlocal risk
        if RISK_RANK[level] > RISK_RANK[risk]:
            risk = level

    # CRITICAL checks
    for tok in sorted(INCOMPLETE_PROOF_TOKENS):
        if static_counts[tok] > 0:
            failed_checks.append(f"incomplete_proof:{tok}={static_counts[tok]}")
            elevate("CRITICAL")

    if static_counts["axiom"] > 0:
        failed_checks.append(f"custom_axiom:axiom={static_counts['axiom']}")
        elevate("CRITICAL")

    if retraction["retracted_ids_referenced"]:
        failed_checks.append(
            f"retraction:retracted_ids_referenced={len(retraction['retracted_ids_referenced'])}"
        )
        elevate("CRITICAL")

    non_std = axiom_hygiene["dynamic_axioms_log"]["non_standard_axioms"]
    if non_std:
        failed_checks.append(f"dynamic_axioms:non_standard={len(non_std)}")
        elevate("CRITICAL")

    # HIGH checks
    for tok in sorted(TRUST_BOUNDARY_TOKENS):
        if static_counts[tok] > 0:
            failed_checks.append(f"trust_boundary:{tok}={static_counts[tok]}")
            elevate("HIGH")

    if retraction["dangling_imports"]:
        failed_checks.append(
            f"retraction:dangling_imports={len(retraction['dangling_imports'])}"
        )
        elevate("HIGH")

    missing_decls = statement_gap["counts"]["MISSING_DECL"]
    if missing_decls > 0:
        failed_checks.append(f"statement_gap:MISSING_DECL={missing_decls}")
        elevate("HIGH")

    # MODERATE checks
    narrowed = statement_gap["counts"]["NARROWED_PREMISE"]
    if narrowed > 0:
        failed_checks.append(f"statement_gap:NARROWED_PREMISE={narrowed}")
        elevate("MODERATE")

    if static_counts["Float"] > 0:
        failed_checks.append(f"numeric_approximation:Float={static_counts['Float']}")
        elevate("MODERATE")

    paper_pct = coverage.get("paper_coverage_pct")
    if paper_pct is not None and paper_pct < 100.0:
        failed_checks.append(f"coverage:paper_coverage_pct={paper_pct}")
        elevate("MODERATE")

    page_pct = coverage.get("page_coverage_pct")
    if page_pct is not None and page_pct < 100.0:
        failed_checks.append(f"coverage:page_coverage_pct={page_pct}")
        elevate("MODERATE")

    if fail_on_risk is not None:
        if fail_on_risk not in ("MODERATE", "HIGH", "CRITICAL"):
            raise ValueError(f"Invalid fail_on_risk threshold: {fail_on_risk!r}")
        passed = RISK_RANK[risk] < RISK_RANK[fail_on_risk]
    else:
        passed = risk == "LOW"

    ci_gate = {
        "passed": passed,
        "exit_code": 0 if passed else 1,
        "failed_checks": failed_checks,
    }
    return risk, ci_gate


def audit_repository(
    repo_root: pathlib.Path,
    manifest: Optional[ManifestData] = None,
    manifest_path: Optional[str] = None,
    axioms_log_text: Optional[str] = None,
    axioms_log_path: Optional[str] = None,
    repo_label: Optional[str] = None,
    repo_url: Optional[str] = None,
    commit_sha: Optional[str] = None,
    upstream_disclaimer: Optional[str] = None,
    fail_on_risk: Optional[str] = None,
    audited_at_utc: Optional[str] = None,
) -> Dict[str, Any]:
    """Run full read-only audit on `repo_root` and return a schema-validated report dict."""
    root = repo_root.resolve()
    scan = scan_repository(root)

    resolved_sha = commit_sha or (manifest.commit_sha if manifest else None)
    if resolved_sha is not None and not _COMMIT_SHA_RE.match(resolved_sha):
        raise ValueError(f"commit_sha must be a 40-char hex string, got {resolved_sha!r}")

    resolved_label = (
        repo_label
        or (manifest.repo_label if manifest and manifest.repo_label else None)
        or root.name
    )
    resolved_url = repo_url or (manifest.repo_url if manifest else None)
    resolved_disclaimer = upstream_disclaimer or (
        manifest.upstream_disclaimer if manifest else None
    )
    timestamp = audited_at_utc or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    coverage = _compute_coverage(scan, manifest)
    statement_gap = _compute_statement_gap(scan, manifest)
    if axioms_log_text is not None:
        dynamic_axioms = parse_axioms_log(axioms_log_text)
    else:
        dynamic_axioms = {
            "provided": False,
            "declarations_checked": 0,
            "non_standard_axioms": [],
        }

    axiom_hygiene = {
        "static_counts": {tok: scan.static_counts[tok] for tok in ALL_HYGIENE_TOKENS},
        "total_static_findings": len(scan.findings),
        "direct_tainted_modules": scan.direct_tainted_modules,
        "transitive_tainted_modules": scan.transitive_tainted_modules,
        "findings": [f.to_dict() for f in scan.findings],
        "dynamic_axioms_log": dynamic_axioms,
    }

    retraction = _compute_retraction_integrity(root, scan, manifest)
    non_vacuity = _compute_non_vacuity(scan, manifest)
    risk_level, ci_gate = _compute_risk_and_gate(
        coverage=coverage,
        statement_gap=statement_gap,
        axiom_hygiene=axiom_hygiene,
        retraction=retraction,
        fail_on_risk=fail_on_risk,
    )

    report: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "tool_version": __version__,
        "source_snapshot": {
            "repo_label": resolved_label,
            "repo_url": resolved_url,
            "commit_sha": resolved_sha,
            "audited_at_utc": timestamp,
            "audit_mode": "manifest" if manifest is not None else "inferred_repo",
            "manifest_path": manifest_path,
            "axioms_log_path": axioms_log_path,
            "upstream_disclaimer": resolved_disclaimer,
            "redistributes_upstream_content": False,
        },
        "metrics": {
            "coverage_pct": coverage,
            "statement_gap": statement_gap,
            "axiom_hygiene_footprint": axiom_hygiene,
            "retraction_dependency_integrity": retraction,
            "non_vacuity_evidence": non_vacuity,
        },
        "risk_level": risk_level,
        "ci_gate": ci_gate,
        "non_goals": list(NON_GOALS),
    }

    schema_errors = validate_report_against_schema(report)
    if schema_errors:
        raise ValueError(
            "Generated report failed internal Schema Draft 2020-12 validation: "
            + "; ".join(schema_errors)
        )

    return report
