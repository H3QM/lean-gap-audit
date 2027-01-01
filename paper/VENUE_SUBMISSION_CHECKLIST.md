# Venue Submission Checklist: CPP / ITP / CICM Short Tool Paper

Target manuscript: *Auditing the Coverage Cliff: A Zero-Dependency Ledger for Statement Gaps, Axiom Hygiene, and Retraction Integrity in Large-Scale AI-Generated Lean 4 Corpora*  
Author: Cosmo Chou (`H3QM Lab`, `cosmo@h3qm.org`, ORCID `0009-0006-5048-1406`)  
Companion software artifact: `lean-gap-audit` (`v1.0.1`, MIT, `https://github.com/H3QM/lean-gap-audit`, DOI `10.5281/zenodo.25867698`)

## 1. Target Venue Format & Page-Limit Adaptation

The current arXiv/Zenodo preprint (`paper/lean_gap_audit_tool_paper.pdf`, 7 pages, single-column `article` class) must be re-typeset to each venue's official template before conference submission:

- **CPP (Certified Programs and Proofs, ACM SIGPLAN)**:
  - Template: `acmart` (`\documentclass[sigplan,10pt,review,anonymous]{acmart}` for review; remove `review,anonymous` for camera-ready).
  - Format: 2-column layout; verify current CFP page limit for short/tool papers (typically 6-8 pages excluding references, or full paper up to 12 pages).
  - Action: Reflow Figure 1 (`tikz` three-layer diagram) and Tables 1-4 using `figure*` / `table*` or compact single-column widths so zero `Overfull \hbox` warnings occur in two-column mode.
- **ITP (Interactive Theorem Proving, LIPIcs)**:
  - Template: `lipics-v2021` (`\documentclass[a4paper,UKenglish,cleveref,autoref,thm-restate]{lipics-v2021}`).
  - Format: Single-column; short/tool papers typically 6-8 pages excluding references (verify current CFP).
  - Action: Replace `newtxtext`/`newtxmath` with LIPIcs default fonts, add CCS concepts and funding/acknowledgements blocks required by LIPIcs.
- **CICM (Conference on Intelligent Computer Mathematics, Springer LNCS)**:
  - Template: `llncs` (`\documentclass[runningheads]{llncs}`).
  - Format: Single-column LNCS; system descriptions / short tool papers typically 6-8 pages including or excluding references per current CFP.
  - Action: Convert `\paragraph` headings and `\begin{thebibliography}` to `splncs04` BibTeX style.

## 2. Double-Blind vs. Single-Blind Policy Check

- **CPP**: Uses lightweight double-blind reviewing.
  - [ ] Remove author name (`Cosmo Chou`), affiliation (`H3QM Lab`), email, and ORCID from the review PDF.
  - [ ] Replace direct GitHub URL (`https://github.com/H3QM/lean-gap-audit`) and Zenodo DOI (`10.5281/zenodo.25867698`) with an anonymized Zenodo/HotCRP archive link during review, or cite the public artifact in third person per the CFP double-blind FAQ.
  - [ ] Keep Case A (`ExactDiscreteCert v1.1.0`, DOI `10.5281/zenodo.25863096`) cited in third person as an external pure-mathematics evaluation corpus.
- **ITP / CICM**: Confirm current year single-blind vs. double-blind rule in the CFP before uploading.
- **Preprint Policy**: arXiv (`cs.LO` / `math.HO`) and Zenodo preprints are explicitly permitted by ACM SIGPLAN (CPP), LIPIcs (ITP), and Springer LNCS (CICM); do not advertise the non-blind preprint to PC members during review.

## 3. Artifact Evaluation (AE) Reproducibility Checklist

Before submitting to any venue with an Artifact Evaluation track (CPP AE / ITP AE):

- [ ] Verify archival DOI resolves cleanly: `https://doi.org/10.5281/zenodo.25867698` (`v1.0.1`, MIT License).
- [ ] Confirm zero-dependency offline execution on Python >= 3.9:
  - `python3 scripts/validate_schema.py`
  - `python3 -m unittest discover -s tests` (38/38 OK)
  - `python3 -m lean_gap_audit --self-test`
- [ ] Confirm deterministic table regeneration from `paper/`:
  - `python3 reproduce_tables.py --edc-repo <path-to-ExactDiscreteCert_v1_1_0>`
- [ ] Confirm pinned `openai/math` (`a2bbc6fd`) audit artifacts redistribute zero upstream `.lean` or `.pdf` files and preserve the upstream "raw research data" disclaimer verbatim.
- [ ] Verify clean-room LaTeX build from `paper/arxiv_submission_lean_gap_audit.tar.gz` (2 source files, 2 `pdflatex` passes, 0 errors, 0 undefined references/citations).

## 4. Portfolio Staggering & Editorial De-Confliction

- **Stagger against JOSS submission (`H3QM_Rational_Fingerprinting`)**:
  - `H3QM_Rational_Fingerprinting` (`v2.2.0`, DOI `10.5281/zenodo.25746753`, 22 EFT theorems) is currently under active review at JOSS.
  - **Action**: Stagger the formal CPP / ITP / CICM conference submission of `lean-gap-audit` so its active review window does not collide with JOSS editorial rounds or create reviewer/author bandwidth overlap. Submitting the arXiv (`cs.LO`/`math.HO`) and Zenodo preprints now establishes timestamped priority without triggering simultaneous peer-review collisions.
- **Zero-Coupling Scope Firewall**:
  - `lean-gap-audit` is strictly a domain-agnostic repository audit ledger for arbitrary Lean 4 codebases.
  - It shares zero code, zero domain axioms, and zero conjecture or physics bindings with `ExactDiscreteCert v1.1.0` (DOI `10.5281/zenodo.25863096`, 113 pure-math theorems) or `H3QM_Rational_Fingerprinting` (DOI `10.5281/zenodo.25746753`, 22 EFT theorems).
  - Never conflate theorem counts across separate repositories or claim that static scanning replaces Lean 4 kernel replay.
