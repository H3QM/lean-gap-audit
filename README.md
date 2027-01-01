# lean-gap-audit

[![Software DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25867698.svg)](https://doi.org/10.5281/zenodo.25867698)
[![Paper DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25869447.svg)](https://doi.org/10.5281/zenodo.25869447)

Read-only statement-gap, axiom hygiene, and retraction integrity auditing for Lean 4 repositories.

**Status**: `v1.0.1` (zero-dependency Python `>= 3.9` engine, Draft 2020-12 JSON Schema validator, built-in regression fixtures, and CLI).

## 30-Second Overview

`lean-gap-audit` is a zero-dependency Python (`>= 3.9`) static and log-assisted auditing tool for multi-paper and multi-module Lean 4 repositories. It produces a deterministic, machine-readable JSON audit ledger validated against JSON Schema Draft 2020-12 (`lean_gap_audit/schemas/audit_report_v1.schema.json`).

## Quickstart

```bash
# Audit any local Lean 4 repository (read-only, inferred_repo mode)
python3 -m lean_gap_audit --repo /path/to/lean4-repo --json

# Audit with a structured paper/claim manifest and #print axioms log
python3 -m lean_gap_audit --repo fixtures/synthetic_389_repo \
  --manifest fixtures/synthetic_389_manifest.json \
  --axioms-log fixtures/sample_axioms.log --json

# Enforce CI gate (non-zero exit code when risk meets or exceeds threshold)
python3 -m lean_gap_audit --repo /path/to/lean4-repo --strict
python3 -m lean_gap_audit --repo /path/to/lean4-repo --fail-on-risk HIGH

# Print the frozen Draft 2020-12 JSON Schema
python3 -m lean_gap_audit --schema

# Run built-in regression self-test and unit test suite
python3 -m lean_gap_audit --self-test
python3 -m unittest discover -s tests -p "test_*.py" -v
```

## Three-Layer Complementary Architecture

1. **Kernel & Challenge-Judge Layer**: Tools such as `lake env lean`, `lean4checker`, `nanoda`, `lean4lean`, `SafeVerify`, `#print axioms`, and `leanprover/comparator` (`lake comparator`). `leanprover/comparator` separates a `challenge` file (target theorem signature with `sorry`) from a `solution` file, exports `.ndjson` via `lean4export`, and replays it in an independent kernel (e.g., Rust `nanoda`, `lean4lean`, or a paranoid kernel) to verify formal signature fidelity without metaprogramming cheats.
2. **Repository-Level Audit Ledger Layer**: `lean-gap-audit` (this project). Audits repository-wide gaps that single-file challenge judges do not inspect:
   - `coverage_pct`: paper/page coverage (`manifest` mode) or module inventory separating `proof_lean_files` from `root_or_config_lean_files` plus `theorem_count` (`inferred_repo` mode).
   - `statement_gap`: deterministic discrete `checklist_flags` and 4-level classification (`EXACT_MATCH`, `NARROWED_PREMISE`, `MISSING_DECL`, `UNFORMALIZED`), with optional clearly labeled heuristic `summary_score`.
   - `axiom_hygiene_footprint`: lexically sound static scan (handling char literals like `'"'`, raw strings `r#"..."#`, interpolated strings `s!"...{expr}..."`, and nested `/- ... -/` comments) for `sorry`, `sorryAx`, `admit`, `axiom`, `native_decide`, `unsafe`, `implemented_by`, `extern`, `csimp`, `partial def`, `opaque`, `Lean.ofReduceBool`, `Lean.trustCompiler`, and `Float`, plus `transitive_tainted_modules` via `import` propagation and optional `--axioms-log` ingestion.
   - `retraction_dependency_integrity`: retracted ID references and dangling imports/references.
   - `non_vacuity_evidence`: unbiased reporting (`not_declared` when no manifest pairing table is provided; recognizes `nc_*`, `counterexample`, `not_*`, `ne_*` patterns and manifest pairs).
3. **Domain Scope Gate Layer**: Independent sibling tools such as `ExactDiscreteCert` (`check_scope` / `scope_gate.py`) for domain-bounded finite rational verification and fail-closed `OOS` abstention.

## Non-Goals

- Does **not** perform Lean kernel replay or type-checking.
- Does **not** adjudicate the mathematical truth of informal proofs in PDFs.
- Does **not** invoke LLMs or probabilistic heuristics to guess informal-to-formal equivalence.
- Does **not** bundle any domain-specific mathematics or physical theory.

## Specification & License

- Full specification: [`SPEC.md`](SPEC.md)
- Output contract: [`lean_gap_audit/schemas/audit_report_v1.schema.json`](lean_gap_audit/schemas/audit_report_v1.schema.json)
- License: MIT ([`LICENSE`](LICENSE))

## Tool Paper & Citation

- Tool paper PDF: [`paper/lean_gap_audit_tool_paper.pdf`](paper/lean_gap_audit_tool_paper.pdf)
- Paper Zenodo DOI: `10.5281/zenodo.25869447` (<https://doi.org/10.5281/zenodo.25869447>)
- Archival software DOI: `10.5281/zenodo.25867698` (<https://doi.org/10.5281/zenodo.25867698>)
- Citation metadata: [`CITATION.cff`](CITATION.cff) (Cosmo Chou, H3QM Lab, `v1.0.1`)
