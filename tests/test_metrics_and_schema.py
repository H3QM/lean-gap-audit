"""Unit tests for lean_gap_audit.metrics, risk gating, and Draft 2020-12 Schema validation."""

from __future__ import annotations

import copy
import pathlib
import tempfile
import unittest

from lean_gap_audit.adapters.json_manifest import load_manifest
from lean_gap_audit.metrics import (
    audit_repository,
    parse_axioms_log,
    validate_report_against_schema,
)

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
FIXTURES_DIR = REPO_ROOT / "fixtures"


class TestMetricsAndSchema(unittest.TestCase):
    def test_synthetic_389_coverage_and_schema_valid(self) -> None:
        manifest = load_manifest(FIXTURES_DIR / "synthetic_389_manifest.json")
        axioms_txt = (FIXTURES_DIR / "sample_axioms.log").read_text(encoding="ascii")
        report = audit_repository(
            repo_root=FIXTURES_DIR / "synthetic_389_repo",
            manifest=manifest,
            manifest_path="fixtures/synthetic_389_manifest.json",
            axioms_log_text=axioms_txt,
            axioms_log_path="fixtures/sample_axioms.log",
        )
        self.assertEqual(validate_report_against_schema(report), [])
        cov = report["metrics"]["coverage_pct"]
        self.assertEqual(cov["mode"], "manifest")
        self.assertEqual(cov["paper_coverage_pct"], 28.21)
        self.assertEqual(cov["page_coverage_pct"], 20.67)
        self.assertEqual(cov["proof_lean_files"], 4)
        self.assertEqual(cov["root_or_config_lean_files"], 2)

    def test_statement_gap_four_level_classifications(self) -> None:
        manifest = load_manifest(FIXTURES_DIR / "synthetic_389_manifest.json")
        report = audit_repository(
            repo_root=FIXTURES_DIR / "synthetic_389_repo",
            manifest=manifest,
        )
        sg = report["metrics"]["statement_gap"]
        self.assertEqual(sg["status"], "evaluated")
        self.assertTrue(sg["summary_score_is_heuristic"])
        self.assertGreaterEqual(sg["counts"]["EXACT_MATCH"], 1)
        self.assertEqual(sg["counts"]["NARROWED_PREMISE"], 1)
        self.assertEqual(sg["counts"]["MISSING_DECL"], 1)
        self.assertEqual(sg["counts"]["UNFORMALIZED"], 1)

    def test_parse_axioms_log_standard_vs_non_standard(self) -> None:
        txt = (FIXTURES_DIR / "sample_axioms.log").read_text(encoding="ascii")
        parsed = parse_axioms_log(txt)
        self.assertTrue(parsed["provided"])
        self.assertEqual(parsed["declarations_checked"], 5)
        self.assertEqual(
            parsed["non_standard_axioms"],
            ["Lean.ofReduceBool", "Synthetic389.synthetic_postulate", "sorryAx"],
        )

    def test_retraction_integrity_direct_and_downstream(self) -> None:
        manifest = load_manifest(FIXTURES_DIR / "synthetic_389_manifest.json")
        report = audit_repository(
            repo_root=FIXTURES_DIR / "synthetic_389_repo",
            manifest=manifest,
        )
        ret = report["metrics"]["retraction_dependency_integrity"]
        self.assertEqual(ret["status"], "violations_found")
        self.assertEqual(ret["retracted_ids_referenced"], ["PAPER-RET-017"])
        self.assertIn("Synthetic389.Downstream", ret["tainted_downstream_modules"])
        self.assertEqual(len(ret["dangling_imports"]), 1)

    def test_non_vacuity_no_penalty_without_manifest(self) -> None:
        report = audit_repository(repo_root=FIXTURES_DIR / "clean_cert_repo")
        nv = report["metrics"]["non_vacuity_evidence"]
        self.assertEqual(nv["status"], "not_declared")
        self.assertIsNone(nv["ratio"])
        self.assertEqual(nv["manifest_pairs_declared"], 0)
        self.assertEqual(nv["pattern_witness_counts"]["nc_prefix"], 1)

    def test_non_vacuity_declared_with_manifest_witness_pair(self) -> None:
        manifest = load_manifest(FIXTURES_DIR / "synthetic_389_manifest.json")
        report = audit_repository(
            repo_root=FIXTURES_DIR / "synthetic_389_repo",
            manifest=manifest,
        )
        nv = report["metrics"]["non_vacuity_evidence"]
        self.assertEqual(nv["status"], "declared")
        self.assertEqual(nv["manifest_pairs_declared"], 1)
        self.assertEqual(nv["manifest_pairs_verified"], 1)
        self.assertEqual(nv["ratio"], 1.0)

    def test_risk_levels_moderate_high_critical(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            # MODERATE: Float only
            (root / "Mod.lean").write_text("def f (x : Float) : Float := x\n", encoding="ascii")
            r_mod = audit_repository(root)
            self.assertEqual(r_mod["risk_level"], "MODERATE")

            # HIGH: add native_decide
            (root / "Hi.lean").write_text("theorem h : 1 = 1 := by native_decide\n", encoding="ascii")
            r_hi = audit_repository(root)
            self.assertEqual(r_hi["risk_level"], "HIGH")

            # CRITICAL: add sorry
            (root / "Crit.lean").write_text("theorem c : True := by sorry\n", encoding="ascii")
            r_crit = audit_repository(root)
            self.assertEqual(r_crit["risk_level"], "CRITICAL")

    def test_fail_on_risk_threshold_gating(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / "Mod.lean").write_text("def f (x : Float) : Float := x\n", encoding="ascii")
            r_pass = audit_repository(root, fail_on_risk="HIGH")
            self.assertTrue(r_pass["ci_gate"]["passed"])
            self.assertEqual(r_pass["ci_gate"]["exit_code"], 0)

            r_fail = audit_repository(root, fail_on_risk="MODERATE")
            self.assertFalse(r_fail["ci_gate"]["passed"])
            self.assertEqual(r_fail["ci_gate"]["exit_code"], 1)

    def test_schema_validator_rejects_additional_properties_and_bad_sha(self) -> None:
        report = audit_repository(repo_root=FIXTURES_DIR / "clean_cert_repo")
        self.assertEqual(validate_report_against_schema(report), [])

        bad_extra = copy.deepcopy(report)
        bad_extra["unexpected_field"] = 123
        errs_extra = validate_report_against_schema(bad_extra)
        self.assertTrue(any("additional property" in e for e in errs_extra))

        bad_sha = copy.deepcopy(report)
        bad_sha["source_snapshot"]["commit_sha"] = "not-a-40-char-sha"
        errs_sha = validate_report_against_schema(bad_sha)
        self.assertTrue(any("pattern" in e for e in errs_sha))

    def test_source_snapshot_provenance_and_non_goals(self) -> None:
        sha = "a" * 40
        report = audit_repository(
            repo_root=FIXTURES_DIR / "clean_cert_repo",
            repo_url="urn:lean-gap-audit:fixture:clean-cert",
            commit_sha=sha,
            upstream_disclaimer="raw research data",
        )
        snap = report["source_snapshot"]
        self.assertEqual(snap["repo_url"], "urn:lean-gap-audit:fixture:clean-cert")
        self.assertEqual(snap["commit_sha"], sha)
        self.assertEqual(snap["upstream_disclaimer"], "raw research data")
        self.assertFalse(snap["redistributes_upstream_content"])
        self.assertGreaterEqual(len(report["non_goals"]), 4)


if __name__ == "__main__":
    unittest.main()
