# lean-gap-audit Specification (Phase 0 Frozen)

- **Version**: `1.0.0` (Phase 0 specification freeze)
- **Schema Contract**: `lean_gap_audit/schemas/audit_report_v1.schema.json` (`schema_version = "1.0.0"`)
- **Runtime**: Python `>= 3.9`, standard library only (`dependencies = []`)
- **Encoding**: Pure 7-bit ASCII across all source, schema, and documentation files

## 1. Frozen Governance Decisions (D1-D6)

- **D1 (Repository & License)**: Standalone open-source repository `H3QM/lean-gap-audit`, MIT License, zero third-party runtime dependencies, pure 7-bit ASCII source and documentation.
- **D2 (External Snapshot Compliance)**: Read-only auditing of third-party repositories (such as `openai/math`) pins an exact 40-character Git commit SHA and UTC ISO-8601 timestamp, never redistributes upstream PDFs or Lean sources, preserves upstream official disclaimers verbatim, and reports strictly objective counts.
- **D3 (Language & Venue Target)**: English-first technical specification, CLI, and documentation targeting formal methods and logic venues (`cs.LO` / `math.HO`).
- **D4 (Strict Physical Isolation)**: Completely isolated in its own repository from sibling projects (`ExactDiscreteCert`, `H3QM_Rational_Fingerprinting`, `Palomar_H3QM`), with zero coupling to any domain-specific theory.
- **D5 (Staggered Publication Cadence)**: Independent release and JOSS submission timeline staggered away from sibling software submissions.
- **D6 (Machine-Readable Contract)**: Every audit run emits JSON validated against JSON Schema Draft 2020-12 (`audit_report_v1.schema.json`) with `additionalProperties: false` and deterministic CI gate exit codes.

## 2. Three-Layer Complementary Architecture

`lean-gap-audit` complements, rather than replaces, Lean 4 kernel verifiers and domain scope checkers:

| Layer | Representative Tools | Primary Responsibility | Boundary / What It Does Not Cover |
| :--- | :--- | :--- | :--- |
| 1. Kernel & Challenge-Judge Layer | `lake env lean`, `lean4checker`, `nanoda`, `lean4lean`, `SafeVerify`, `#print axioms`, `leanprover/comparator` (`lake comparator`) | Type-checking, independent kernel replay, and tamper-resistant challenge judging. `leanprover/comparator` separates a `challenge` file (target theorem signature with `sorry`) from a `solution` file, exports `.ndjson` via `lean4export`, and replays it in an independent kernel (e.g., Rust `nanoda`, `lean4lean`, or a paranoid kernel) to verify signature fidelity without metaprogramming cheats. | Operates on already-written individual challenge files. Does not measure repository-wide unformalized coverage cliffs across multi-paper corpora (e.g., dozens of papers / tens of thousands of pages with sparse coverage), does not detect whether a challenge statement silently narrowed premises relative to a paper's title/abstract, and does not track cross-manuscript retraction chains. |
| 2. Repository-Level Audit Ledger Layer | `lean-gap-audit` (this project) | Read-only, deterministic, repository-wide ledger across five objective metrics (coverage, statement-gap flags, axiom hygiene with transitive import taint, retraction integrity, and non-vacuity evidence). | Does not execute Lean kernel replay or adjudicate informal mathematical truth in prose. |
| 3. Domain Scope Gate Layer | Independent sibling tools, e.g., `ExactDiscreteCert` (`check_scope` / `scope_gate.py`) | Domain-specific finite rational verification with explicit scope boundaries and fail-closed `OOS` (out-of-scope) abstention. | Scoped to a specific mathematical domain; does not audit arbitrary external Lean 4 repositories. |

## 3. Five Objective Metrics

All metrics are computed deterministically from local read-only files and optional user-supplied manifests or `#print axioms` logs.

### 3.1 `coverage_pct`

Measures formalization footprint in one of two explicit modes:
- **`manifest` mode**: Computes `paper_coverage_pct` (`formalized_papers / cataloged_papers * 100`) and `page_coverage_pct` (`formalized_pages / cataloged_pages * 100`) from a structured catalog manifest.
- **`inferred_repo` mode**: When no paper manifest is supplied, computes module-level inventory directly from the repository tree, explicitly separating `proof_lean_files` from `root_or_config_lean_files` (e.g., `lakefile.lean`, root barrel import files) and reporting `theorem_count` across proof files so configuration files do not distort proof counts. Both `paper_coverage_pct` and `page_coverage_pct` are `null` in this mode.

### 3.2 `statement_gap`

De-subjectified structural gap reporting between informal catalog claims and formal Lean 4 declarations:
- **Primary output**: A deterministic discrete boolean feature vector (`checklist_flags`) per audited item paired with a 4-level classification:
  - `EXACT_MATCH`: Target declaration exists and no premise-narrowing or signature-mismatch flags triggered.
  - `NARROWED_PREMISE`: Target declaration exists, but deterministic checklist flags detect narrowed domain assumptions, extra side hypotheses, or restricted parameter ranges relative to the cataloged claim.
  - `MISSING_DECL`: Catalog references a Lean file or declaration that cannot be located.
  - `UNFORMALIZED`: Catalog item has no associated Lean formalization.
- **Regex hygiene**: All lexical pattern checks use strict word-boundary regular expressions (`\b...\b`) to prevent substring false positives.
- **Optional `summary_score`**: If emitted, `summary_score` is explicitly marked by `"summary_score_is_heuristic": true` and documented as a configurable heuristic summary derived from `checklist_flags`, never a semantic truth score.

### 3.3 `axiom_hygiene_footprint`

Combines sound static lexical scanning, import-graph taint propagation, and optional dynamic `#print axioms` log ingestion:
- **Lexical soundness**: Before scanning for hygiene tokens, the Lean 4 lexer strips or masks:
  - Character literals including escaped quotes such as `'"'` and `'\''`.
  - Raw string literals `r#"..."#` with arbitrary matching `#` counts.
  - Interpolated strings `s!"...{expr}..."`, ignoring literal string segments while still scanning code inside `{expr}` interpolations.
  - Single-line comments (`-- ...`) and arbitrarily nested block comments (`/- ... -/`).
- **Flagged static constructs and categories**:

| Category | Flagged Tokens |
| :--- | :--- |
| `incomplete_proof` | `sorry`, `sorryAx`, `admit` |
| `custom_axiom` | `axiom` |
| `trust_boundary` | `native_decide`, `unsafe`, `implemented_by`, `extern`, `csimp`, `partial def`, `opaque`, `Lean.ofReduceBool`, `Lean.trustCompiler` |
| `numeric_approximation` | `Float` |

- **Transitive taint propagation**: Constructs the static `import` dependency graph across repository modules and records both `direct_tainted_modules` and `transitive_tainted_modules` (every module that directly or transitively imports a tainted module).
- **Optional dynamic verification (`--axioms-log`)**: Parses real `#print axioms` output captured from Lean 4 builds to cross-check static findings against kernel-reported non-standard axiom dependencies.

### 3.4 `retraction_dependency_integrity`

Tracks repository integrity against retracted manuscripts and broken dependency references:
- Detects references to retracted paper or artifact IDs supplied via manifest or retraction registry.
- Detects dangling `import` statements (referencing missing local modules) and unresolved cross-manuscript or declaration references.
- Reports both direct retraction hits (`retracted_ids_referenced`) and downstream modules transitively depending on retracted items (`tainted_downstream_modules`).

### 3.5 `non_vacuity_evidence`

Designed to eliminate self-defined naming bias when auditing external repositories:
- **No-penalty default**: If no manifest explicitly declares non-vacuity / negative-control pairings, `status` is reported as `"not_declared"` and `ratio` is `null`. External repositories are never penalized with a `0.0` score merely for not adopting a custom naming convention.
- **Pattern & manifest detection**: Reports advisory counts for common counterexample and non-vacuity witness naming patterns (`nc_*`, `counterexample`, `not_*`, `ne_*`) under `pattern_witness_counts`, and evaluates explicit manifest theorem-to-witness pairing tables when provided (`status = "declared"`).

## 4. Risk Levels & CI Gate Contract

Every report computes a deterministic `risk_level` (`LOW`, `MODERATE`, `HIGH`, `CRITICAL`) and a `ci_gate` object (`passed`, `exit_code`, `failed_checks`):
- `CRITICAL`: Any `sorry`/`sorryAx`/`admit`, custom `axiom`, `retracted_ids_referenced`, or non-standard kernel axiom in `--axioms-log`.
- `HIGH`: Any `trust_boundary` token (`native_decide`, `unsafe`, `implemented_by`, `extern`, `csimp`, `partial def`, `opaque`, `Lean.ofReduceBool`, `Lean.trustCompiler`), dangling imports, or `MISSING_DECL`.
- `MODERATE`: `NARROWED_PREMISE` flags, `Float` occurrences, or partial manifest coverage (`paper_coverage_pct < 100.0`).
- `LOW`: Zero findings across all active checks.
- **CLI contract (Phase 1)**: `lean-gap-audit` exposes `--schema` (prints the frozen Draft 2020-12 schema), `--self-test` (runs built-in regression fixtures), `--manifest <path>`, `--axioms-log <path>`, and `--strict` (non-zero exit code when `ci_gate.passed` is `false`).

## 5. Honest Non-Goals

`lean-gap-audit` explicitly commits to four non-goals:
1. **No kernel replay**: It does not replace `lake env lean`, `lean4checker`, `nanoda`, or `leanprover/comparator` for type-checking or proof soundness.
2. **No informal mathematical adjudication**: It does not judge whether informal prose proofs in PDFs are mathematically correct.
3. **No black-box LLM equivalence guessing**: It contains zero LLM API calls or probabilistic scoring inside the auditing engine; every output is deterministic and reproducible offline.
4. **No domain-theory binding**: It embeds no domain-specific mathematical conjectures or physical theories.

## 6. External Snapshot Compliance Protocol (D2)

When auditing any third-party repository (e.g., `openai/math`):
1. **Immutable Provenance**: Record the repository URL, exact 40-character hexadecimal commit SHA, and UTC ISO-8601 inspection timestamp in `source_snapshot`.
2. **Zero Redistribution**: Never commit, vendor, or redistribute upstream PDFs or Lean source code; local read-only clones must live under `.snapshot_cache/` (gitignored), and `source_snapshot.redistributes_upstream_content` is fixed to `false`.
3. **Verbatim Disclaimer Preservation**: Carry any upstream official status disclaimer verbatim in `source_snapshot.upstream_disclaimer` (for example, `"raw research data"`).
4. **Objective Reporting Only**: Reports state verifiable counts, flags, and file paths without editorial value judgments.
