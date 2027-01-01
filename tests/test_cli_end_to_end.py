"""End-to-end CLI tests for lean_gap_audit.cli."""

from __future__ import annotations

import contextlib
import io
import json
import pathlib
import tempfile
import unittest

from lean_gap_audit.cli import main
from lean_gap_audit.metrics import validate_report_against_schema

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
FIXTURES_DIR = REPO_ROOT / "fixtures"


def _run_cli(argv: list[str]) -> tuple[int, str, str]:
    stdout_buf = io.StringIO()
    stderr_buf = io.StringIO()
    with contextlib.redirect_stdout(stdout_buf), contextlib.redirect_stderr(stderr_buf):
        rc = main(argv)
    return rc, stdout_buf.getvalue(), stderr_buf.getvalue()


class TestCliEndToEnd(unittest.TestCase):
    def test_schema_flag_outputs_valid_draft_2020_12_json(self) -> None:
        rc, out, err = _run_cli(["--schema"])
        self.assertEqual(rc, 0, err)
        schema = json.loads(out)
        self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertFalse(schema["additionalProperties"])

    def test_self_test_flag_passes(self) -> None:
        rc, out, err = _run_cli(["--self-test"])
        self.assertEqual(rc, 0, err)
        self.assertIn("SELF-TEST PASS", out)

    def test_clean_repo_json_strict_exits_zero(self) -> None:
        rc, out, err = _run_cli(
            ["--repo", str(FIXTURES_DIR / "clean_cert_repo"), "--json", "--strict"]
        )
        self.assertEqual(rc, 0, err)
        report = json.loads(out)
        self.assertEqual(validate_report_against_schema(report), [])
        self.assertEqual(report["risk_level"], "LOW")
        self.assertTrue(report["ci_gate"]["passed"])

    def test_synthetic_389_strict_exits_nonzero(self) -> None:
        rc, out, err = _run_cli(
            [
                "--repo",
                str(FIXTURES_DIR / "synthetic_389_repo"),
                "--manifest",
                str(FIXTURES_DIR / "synthetic_389_manifest.json"),
                "--json",
                "--strict",
            ]
        )
        self.assertEqual(rc, 1)
        report = json.loads(out)
        self.assertEqual(validate_report_against_schema(report), [])
        self.assertEqual(report["risk_level"], "CRITICAL")
        self.assertFalse(report["ci_gate"]["passed"])

    def test_fail_on_risk_allows_moderate_when_threshold_high(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / "OnlyFloat.lean").write_text("def g (x : Float) : Float := x\n", encoding="ascii")
            rc_high, _, _ = _run_cli(["--repo", str(root), "--fail-on-risk", "HIGH"])
            self.assertEqual(rc_high, 0)
            rc_mod, _, _ = _run_cli(["--repo", str(root), "--fail-on-risk", "MODERATE"])
            self.assertEqual(rc_mod, 1)

    def test_axioms_log_elevates_clean_repo_to_critical(self) -> None:
        rc, out, _ = _run_cli(
            [
                "--repo",
                str(FIXTURES_DIR / "clean_cert_repo"),
                "--axioms-log",
                str(FIXTURES_DIR / "sample_axioms.log"),
                "--json",
                "--strict",
            ]
        )
        self.assertEqual(rc, 1)
        report = json.loads(out)
        self.assertEqual(report["risk_level"], "CRITICAL")
        self.assertIn("sorryAx", report["metrics"]["axiom_hygiene_footprint"]["dynamic_axioms_log"]["non_standard_axioms"])

    def test_snapshot_metadata_flags_roundtrip(self) -> None:
        sha = "0123456789abcdef0123456789abcdef01234567"
        rc, out, err = _run_cli(
            [
                "--repo",
                str(FIXTURES_DIR / "clean_cert_repo"),
                "--source-url",
                "https://github.com/example/repo",
                "--commit-sha",
                sha,
                "--upstream-disclaimer",
                "raw research data",
                "--json",
            ]
        )
        self.assertEqual(rc, 0, err)
        report = json.loads(out)
        snap = report["source_snapshot"]
        self.assertEqual(snap["repo_url"], "https://github.com/example/repo")
        self.assertEqual(snap["commit_sha"], sha)
        self.assertEqual(snap["upstream_disclaimer"], "raw research data")

    def test_invalid_commit_sha_returns_exit_2(self) -> None:
        rc, _, err = _run_cli(
            [
                "--repo",
                str(FIXTURES_DIR / "clean_cert_repo"),
                "--commit-sha",
                "shortsha",
            ]
        )
        self.assertEqual(rc, 2)
        self.assertIn("commit_sha", err)


if __name__ == "__main__":
    unittest.main()
