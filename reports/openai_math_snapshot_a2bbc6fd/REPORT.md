# Read-Only Empirical Audit of `openai/math` Snapshot (`a2bbc6fd`)

## 1. Snapshot Provenance and Scope

- **Upstream Repository**: `https://github.com/openai/math` (License: `Apache-2.0`)
- **Pinned Commit SHA**: `a2bbc6fd79ca59f967fa6599169d1e688ca75185`
- **Capture Timestamp (UTC)**: `2027-01-01T11:57:40Z`
- **Audit Timestamp (UTC)**: `2027-01-01T11:59:37Z`
- **Upstream Lean Toolchain**: `leanprover/lean4:v4.34.1` (for reference, `ExactDiscreteCert v1.1.0` uses `leanprover/lean4:v4.35.0-rc2`)
- **Upstream Disclaimer**: `"In our view, these manuscripts are best understood as a form of raw research data, rather than polished academic papers."`
- **Redistribution Policy**: `redistributes_upstream_content = false`. This report records only aggregate measurements, metadata, declaration identifiers, and brief factual scope notes; no upstream `.lean` or `.pdf` bodies are redistributed.
- **Methodology Note**: This audit evaluates repository coverage, metadata consistency, retraction records, and static scanner performance. It makes no claim regarding the mathematical truth or falsity of any upstream manuscript.

## 2. Stress Test of `lean-gap-audit` on `lean/ComparatorChallenges/`

Running `lean-gap-audit` in read-only mode over the sparse checkout of `lean/ComparatorChallenges/` (1,271 total files: 764 `.lean`, 505 `.json`, 1 `README.md`, 1 `NOTICE`) completed in **3.079 seconds** with exit code `0` and passed full JSON Schema Draft 2020-12 structural validation (`audit_report_v1.schema.json`).

### 2.1 Challenge-Interface Interpretation

By design of `leanprover/comparator`, files under `lean/ComparatorChallenges/` are **challenge signature specifications** that intentionally place `sorry` in target theorem bodies so that an independent kernel (`nanoda` or `lean4lean` via `lean4export`) can verify that a separate solution file proves the exact same declaration type. Accordingly, the `sorry` count below measures scanner fidelity on Mathlib-scale Lean 4 interfaces and must **not** be interpreted as incomplete solution proofs.

### 2.2 Static Hygiene Counts (All 14 Tracked Categories)

| Category | Count | Interpretation |
| --- | ---: | --- |
| `sorry` | 689 | Intentional target-signature placeholders across 505 challenge modules |
| `sorryAx` | 0 | Clean |
| `admit` | 0 | Clean (5 English docstring occurrences masked by lexer) |
| `axiom` | 0 | Clean |
| `native_decide` | 0 | Clean |
| `unsafe` | 0 | Clean |
| `implemented_by` | 0 | Clean |
| `extern` | 0 | Clean |
| `csimp` | 0 | Clean |
| `partial def` | 0 | Clean |
| `opaque` | 0 | Clean (1 English comment occurrence masked by lexer) |
| `Lean.ofReduceBool` | 0 | Clean |
| `Lean.trustCompiler` | 0 | Clean |
| `Float` | 0 | Clean |

- **Declarations scanned**: `2,707` theorems across `764` `.lean` files (`763` proof/interface modules + `1` root/config file).
- **Lexer false-positive verification**: An independent unstripped regex pass over all 764 `.lean` files produces 6 false positives (`5` occurrences of the English verb `admit` in docstrings such as `CauchyHorizonBranching.lean:1741`, `DefocusingNLS.lean:267`, `CohomologyStalkVanishing.lean:112`, and `1` occurrence of `opaque` in a comment at `Basic.lean:105`). After `mask_lean_source`, all 6 false positives are eliminated (`0` false positives, `0` false negatives across all 14 categories).
- **Dangling imports (`566`)**: Expected artifact of scanning `lean/ComparatorChallenges/` in isolation without sibling `OAI/` and `HodgeConjecture/` directories (`3` `OAI.*` imports and `563` `HodgeConjectureCMAbelianVarieties/*` cross-directory imports).
- **Non-vacuity naming witnesses**: `counterexample = 36`, `not_prefix = 5`, `nc_prefix = 0`, `ne_prefix = 0`.
- **Tool defects discovered**: `0` (`lean-gap-audit` test suite remains `38/38 OK` in `0.032s`).

## 3. Repository-Level Catalog and Metadata Consistency

- **`README.md` and `CONTENTS.md` headers**: Both report `821 manuscripts` across `386 result families`.
- **Direct count in `CONTENTS.md`**: Exactly `821` manuscript entries (`&emsp;[...]`) across `386` family headings numbered `001` through `391`, with 5 unused/removed family numbers (`045, 061, 070, 123, 163`).
- **Stale ratio in `README.md`**: `README.md` still cites `"~42% top-line results formalized"`, which matches the **2026-10-07** `history.md` milestone (`300 / 719 = ~42%`) prior to the November-December 2026 additions.
- **`lean/formalization.yaml` (`version: "v0.4"`)**:
  - `status.scope`: `"Partial progress."`; `review.status`: `unchecked`; `automation.methods`: `["agent"]`.
  - `sources`: `240` articles; `related_formalizations`: `42`.
  - `status.main_results`: `371` entries total, comprising `349` entries with a `comparator_config` (`278` unique `.json` configs) and `22` entries without a `comparator_config` (including 5 `OAI.NumberTheory.Langlands.*` entries).
- **`lean/docs/`**: `259` family-level documentation files.
- **2026-10-07 Retraction Record (`history.md`)**: A sign error in *Algebraicity of Weil classes on split abelian eightfolds* invalidated a stabilization-trace cancellation argument and the construction used by two dependent papers, leading to the withdrawal of **3** manuscripts (*Algebraicity of Weil classes on split abelian eightfolds*, *Algebraicity of Kuga-Satake Correspondences for K3 Surfaces*, *The rational Hodge conjecture for products of K3 surfaces*), alongside **14** revised manuscripts and **13** downstream citation updates.

## 4. Families 388-391 First-Hand Ledger (Released 2026-12-31)

| Family | Topic | Papers in `history.md` | Papers in `lean/docs/` | Doc Listing Ratio | Comparator Table Links | Unique `.lean` Files |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 388 | Robust blowup in unforced 3D Navier-Stokes | 5 | 5 | 100.00% | 12 | 7 |
| 389 | The arithmetic tensor curve | 39 (29 main + 10 lettered) | 11 (`I..VIII, XI..XIII`) | 28.21% | 11 | 11 |
| 390 | Failure of weak and strong cosmic censorship in vacuum | 6 | 6 | 100.00% | 8 | 7 |
| 391 | Newtonian explosions, computation and the semiclassical limit | 5 | 5 | 100.00% | 8 | 6 |
| **Total** | **Families 388-391** | **55** | **27** | **49.09%** | **39** | **31** |

All 31 unique `.lean` challenge files linked from `lean/docs/388.md` through `lean/docs/391.md` have matching `.json` comparator configs in `lean/ComparatorChallenges/` and appear in `lean/formalization.yaml`.

### 4.1 Key Structural Observations on Family 389 (`The arithmetic tensor curve`)

1. **Manuscript-level coverage gap**: `history.md` catalogs **39** manuscripts (`I..XXIX` plus 10 lettered companion papers: `VII.A, VII.B, X.A, XV.A, XV.B, XVI.A, XVI.B, XVI.C, XVI.D, XXVI.A`), whereas `lean/docs/389.md` lists **11** papers (`I..VIII, XI..XIII`, `28.21%`), leaving **28** cataloged papers outside the `389.md` formalization scope table.
2. **File scale and custom interface packaging**: Challenge files in Family 389 span from `26` lines (`UnramifiedFontaineMazur.lean`) and `41` lines (`HeckeRiemannHypothesis.lean`) up to `661` lines (`BlochKato.lean`) and `1,180` lines (`GaloisReciprocity.lean`). Nine of the eleven challenges (`GeneralizedRamanujan`, `GrandRiemannHypothesis`, `StrongArtin`, `LanglandsFunctoriality`, `GlobalLanglandsGroup`, `WeightMonodromy`, `GaloisReciprocity`, `HasseWeil`, `BlochKato`) quantify existentially over custom local structures defined inside each challenge file (such as `Completions`, `Atlas`, `Closures`, `Beaker`, `World`) rather than binding directly to pre-existing Mathlib automorphic or L-function APIs.
3. **Explicit scope qualifiers documented in `389.md` and challenge signatures**:
   - `GrandRiemannHypothesis.lean`: Euler products away from finitely many places; zeros with positive real part for unitary cuspidal representations of `GL_n`.
   - `HeckeRiemannHypothesis.lean`: unitary Hecke characters; zeros in the open critical strip.
   - `UnramifiedFontaineMazur.lean`: continuous `p`-adic Galois representations unramified above `p` and outside finitely many other places.
   - `BlochKato.lean`: geometric Galois representations restricted to weight `-1`.
   - `HasseWeil.lean`: smooth proper varieties of pure dimension with good models at cofinite finite places.

### 4.2 Complementary Role vs. `leanprover/comparator`

This snapshot demonstrates why `leanprover/comparator` and `lean-gap-audit` are strictly complementary: `comparator` enforces kernel-level declaration equivalence between a challenge file and a solution file via `lean4export` + `nanoda`/`lean4lean`, while `lean-gap-audit` surfaces corpus-level coverage gaps (`11/39` in Family 389), stale repository ratios (`~42%`), unreviewed `formalization.yaml` status (`unchecked`), custom challenge-interface packaging, and historical retraction chains (`2026-10-07`).
