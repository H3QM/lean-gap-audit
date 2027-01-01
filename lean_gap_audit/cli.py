"""Command-line interface for lean-gap-audit."""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
from typing import Any, Dict, List, Optional, Sequence

from lean_gap_audit import __version__
from lean_gap_audit.adapters.json_manifest import load_manifest
from lean_gap_audit.metrics import (
    SCHEMA_PATH,
    audit_repository,
    validate_report_against_schema,
)

REPO_BASE = pathlib.Path(__file__).resolve().parent.parent
FIXTURES_DIR = REPO_BASE / "fixtures"


def _format_human_summary(report: Dict[str, Any]) -> str:
    snap = report["source_snapshot"]
    cov = report["metrics"]["coverage_pct"]
    sg = report["metrics"]["statement_gap"]
    ax = report["metrics"]["axiom_hygiene_footprint"]
    ret = report["metrics"]["retraction_dependency_integrity"]
    nv = report["metrics"]["non_vacuity_evidence"]
    gate = report["ci_gate"]

    lines = [
        f"lean-gap-audit v{report['tool_version']} | repo={snap['repo_label']} | mode={snap['audit_mode']}",
        f"risk_level={report['risk_level']} | ci_gate.passed={gate['passed']} | failed_checks={len(gate['failed_checks'])}",
        (
            f"coverage: proof_lean_files={cov['proof_lean_files']} "
            f"root_or_config={cov['root_or_config_lean_files']} "
            f"total={cov['total_lean_files']} theorems={cov['theorem_count']} "
            f"paper_pct={cov['paper_coverage_pct']} page_pct={cov['page_coverage_pct']}"
        ),
        (
            f"statement_gap: status={sg['status']} counts={sg['counts']} "
            f"heuristic_summary={sg['summary_score']}"
        ),
        (
            f"axiom_hygiene: static_findings={ax['total_static_findings']} "
            f"direct_tainted={len(ax['direct_tainted_modules'])} "
            f"transitive_tainted={len(ax['transitive_tainted_modules'])} "
            f"dynamic_non_std={len(ax['dynamic_axioms_log']['non_standard_axioms'])}"
        ),
        (
            f"retraction: status={ret['status']} "
            f"retracted_hits={len(ret['retracted_ids_referenced'])} "
            f"dangling_imports={len(ret['dangling_imports'])} "
            f"downstream_tainted={len(ret['tainted_downstream_modules'])}"
        ),
        (
            f"non_vacuity: status={nv['status']} "
            f"pairs={nv['manifest_pairs_verified']}/{nv['manifest_pairs_declared']} "
            f"ratio={nv['ratio']} patterns={nv['pattern_witness_counts']}"
        ),
    ]
    if gate["failed_checks"]:
        lines.append("failed_checks: " + ", ".join(gate["failed_checks"]))
    return "\n".join(lines)


def run_self_test() -> int:
    """Execute built-in regression fixtures and validate every report against Draft 2020-12 Schema."""
    checks: List[str] = []

    # 1. Synthetic Family 389 fixture
    syn_repo = FIXTURES_DIR / "synthetic_389_repo"
    syn_manifest_path = FIXTURES_DIR / "synthetic_389_manifest.json"
    axioms_log_path = FIXTURES_DIR / "sample_axioms.log"
    if not syn_repo.is_dir() or not syn_manifest_path.is_file():
        print("SELF-TEST ERROR: missing synthetic_389 fixtures", file=sys.stderr)
        return 1

    syn_manifest = load_manifest(syn_manifest_path)
    axioms_text = axioms_log_path.read_text(encoding="utf-8") if axioms_log_path.is_file() else None
    syn_report = audit_repository(
        repo_root=syn_repo,
        manifest=syn_manifest,
        manifest_path=str(syn_manifest_path),
        axioms_log_text=axioms_text,
        axioms_log_path=str(axioms_log_path) if axioms_text is not None else None,
    )
    errs = validate_report_against_schema(syn_report)
    if errs:
        print(f"SELF-TEST ERROR (synthetic_389 schema): {errs}", file=sys.stderr)
        return 1
    assert syn_report["risk_level"] == "CRITICAL", "synthetic_389 must be CRITICAL"
    assert syn_report["metrics"]["coverage_pct"]["page_coverage_pct"] == 20.67
    assert len(syn_report["metrics"]["retraction_dependency_integrity"]["retracted_ids_referenced"]) >= 1
    assert len(syn_report["metrics"]["axiom_hygiene_footprint"]["transitive_tainted_modules"]) >= 1
    checks.append("synthetic_389=OK")

    # 2. Clean negative-control fixture
    clean_repo = FIXTURES_DIR / "clean_cert_repo"
    if not clean_repo.is_dir():
        print("SELF-TEST ERROR: missing clean_cert_repo fixture", file=sys.stderr)
        return 1
    clean_report = audit_repository(repo_root=clean_repo)
    errs = validate_report_against_schema(clean_report)
    if errs:
        print(f"SELF-TEST ERROR (clean_cert_repo schema): {errs}", file=sys.stderr)
        return 1
    assert clean_report["risk_level"] == "LOW", f"clean_cert_repo expected LOW, got {clean_report['risk_level']}"
    assert clean_report["metrics"]["non_vacuity_evidence"]["status"] == "not_declared"
    assert clean_report["metrics"]["non_vacuity_evidence"]["ratio"] is None
    checks.append("clean_cert_repo=OK")

    # 3. Adversarial lexer fixture
    adv_repo = FIXTURES_DIR / "adversarial_lexer_cases"
    if not adv_repo.is_dir():
        print("SELF-TEST ERROR: missing adversarial_lexer_cases fixture", file=sys.stderr)
        return 1
    adv_report = audit_repository(repo_root=adv_repo)
    errs = validate_report_against_schema(adv_report)
    if errs:
        print(f"SELF-TEST ERROR (adversarial_lexer_cases schema): {errs}", file=sys.stderr)
        return 1
    counts = adv_report["metrics"]["axiom_hygiene_footprint"]["static_counts"]
    assert counts["sorry"] == 1, f"expected exactly 1 interpolated sorry, got {counts['sorry']}"
    assert counts["admit"] == 1
    assert counts["csimp"] == 1
    assert counts["partial def"] == 1
    assert counts["opaque"] == 1
    assert counts["Lean.trustCompiler"] == 1
    assert "Main" in adv_report["metrics"]["axiom_hygiene_footprint"]["transitive_tainted_modules"]
    checks.append("adversarial_lexer_cases=OK")

    print("SELF-TEST PASS: " + ", ".join(checks))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lean-gap-audit",
        description="Read-only statement-gap, axiom hygiene, and retraction integrity auditing for Lean 4 repositories.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--repo", type=str, default=None, help="Path to Lean 4 repository to audit (read-only).")
    parser.add_argument("--manifest", type=str, default=None, help="Optional path to JSON catalog manifest.")
    parser.add_argument("--axioms-log", type=str, default=None, help="Optional path to #print axioms output log.")
    parser.add_argument("--schema", action="store_true", help="Print the frozen Draft 2020-12 JSON Schema and exit.")
    parser.add_argument("--json", action="store_true", help="Emit full machine-readable JSON audit report.")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Return non-zero exit code when ci_gate.passed is false.",
    )
    parser.add_argument(
        "--fail-on-risk",
        choices=["MODERATE", "HIGH", "CRITICAL"],
        default=None,
        help="Return non-zero exit code if risk_level meets or exceeds this threshold.",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run built-in synthetic, clean, and adversarial fixtures with Schema validation.",
    )
    parser.add_argument("--repo-label", type=str, default=None, help="Override repository display label.")
    parser.add_argument("--source-url", type=str, default=None, help="Record upstream repository URL in source_snapshot.")
    parser.add_argument("--commit-sha", type=str, default=None, help="Record pinned 40-char Git commit SHA.")
    parser.add_argument(
        "--upstream-disclaimer",
        type=str,
        default=None,
        help="Carry upstream official status disclaimer verbatim in source_snapshot.",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.schema:
        sys.stdout.write(SCHEMA_PATH.read_text(encoding="ascii"))
        return 0

    if args.self_test:
        return run_self_test()

    if not args.repo:
        parser.error("--repo <dir> is required unless --schema or --self-test is given.")

    repo_path = pathlib.Path(args.repo)
    if not repo_path.is_dir():
        print(f"ERROR: repository path is not a directory: {repo_path}", file=sys.stderr)
        return 2

    manifest_data = None
    manifest_path_str = None
    if args.manifest:
        mpath = pathlib.Path(args.manifest)
        if not mpath.is_file():
            print(f"ERROR: manifest file not found: {mpath}", file=sys.stderr)
            return 2
        manifest_data = load_manifest(mpath)
        manifest_path_str = str(mpath)

    axioms_text = None
    axioms_path_str = None
    if args.axioms_log:
        apath = pathlib.Path(args.axioms_log)
        if not apath.is_file():
            print(f"ERROR: axioms log file not found: {apath}", file=sys.stderr)
            return 2
        axioms_text = apath.read_text(encoding="utf-8", errors="replace")
        axioms_path_str = str(apath)

    try:
        report = audit_repository(
            repo_root=repo_path,
            manifest=manifest_data,
            manifest_path=manifest_path_str,
            axioms_log_text=axioms_text,
            axioms_log_path=axioms_path_str,
            repo_label=args.repo_label,
            repo_url=args.source_url,
            commit_sha=args.commit_sha,
            upstream_disclaimer=args.upstream_disclaimer,
            fail_on_risk=args.fail_on_risk,
        )
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=True))
    else:
        print(_format_human_summary(report))

    if args.strict or args.fail_on_risk is not None:
        return int(report["ci_gate"]["exit_code"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
