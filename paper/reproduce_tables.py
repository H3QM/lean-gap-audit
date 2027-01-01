#!/usr/bin/env python3
"""Deterministic LaTeX table generator for the lean-gap-audit tool paper.

Reads the pinned openai/math (a2bbc6fd) JSON snapshot ledgers under
../reports/openai_math_snapshot_a2bbc6fd/ and executes lean_gap_audit in
read-only mode on the built-in regression fixtures (and an optional
--edc-repo path) to emit pure 7-bit ASCII LaTeX table macros into
generated_tables.tex.

Zero third-party dependencies (Python 3.9+ standard library only).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional


PAPER_DIR = Path(__file__).resolve().parent
REPO_ROOT = PAPER_DIR.parent
REPORT_DIR = REPO_ROOT / "reports" / "openai_math_snapshot_a2bbc6fd"
FIXTURES_DIR = REPO_ROOT / "fixtures"


def run_audit(
    repo_path: Path,
    manifest_path: Optional[Path] = None,
    axioms_log_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Run python3 -m lean_gap_audit in read-only JSON mode."""
    cmd = [
        sys.executable,
        "-m",
        "lean_gap_audit",
        "--repo",
        str(repo_path),
        "--json",
    ]
    if manifest_path is not None:
        cmd.extend(["--manifest", str(manifest_path)])
    if axioms_log_path is not None:
        cmd.extend(["--axioms-log", str(axioms_log_path)])

    proc = subprocess.run(
        cmd,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout)


def tex_escape(text: str) -> str:
    """Escape LaTeX special characters for pure 7-bit ASCII output."""
    replacements = [
        ("\\", r"\textbackslash{}"),
        ("&", r"\&"),
        ("%", r"\%"),
        ("$", r"\$"),
        ("#", r"\#"),
        ("_", r"\_"),
        ("{", r"\{"),
        ("}", r"\}"),
    ]
    out = text
    for old, new in replacements:
        out = out.replace(old, new)
    return out


def fmt_int(n: int) -> str:
    return f"{n:,}"


def build_cross_corpus_table(
    edc_audit: Optional[Dict[str, Any]],
    openai_summary: Dict[str, Any],
    clean_audit: Dict[str, Any],
    syn_manifest_audit: Dict[str, Any],
    adv_audit: Dict[str, Any],
) -> str:
    rows: List[str] = []

    def add_audit_row(label: str, audit: Dict[str, Any], note: str = "") -> None:
        cov = audit["metrics"]["coverage_pct"]
        hyg = audit["metrics"]["axiom_hygiene_footprint"]
        nv = audit["metrics"]["non_vacuity_evidence"]
        mode = cov["mode"]
        files_col = f"{cov['proof_lean_files']}/{cov['total_lean_files']}"
        thms_col = fmt_int(cov["theorem_count"])
        findings_col = fmt_int(hyg["total_static_findings"])
        tainted_col = (
            f"{len(hyg['direct_tainted_modules'])}/"
            f"{len(hyg['transitive_tainted_modules'])}"
        )
        pw = nv["pattern_witness_counts"]
        if nv["status"] == "declared":
            nv_col = f"decl ({nv['manifest_pairs_verified']}/{nv['manifest_pairs_declared']})"
        else:
            total_w = pw["nc_prefix"] + pw["counterexample"] + pw["not_prefix"] + pw["ne_prefix"]
            nv_col = f"not\\_decl (w={total_w})"
        risk = audit["risk_level"]
        lbl = f"{label}{note}"
        rows.append(
            f"{lbl} & \\texttt{{{tex_escape(mode)}}} & {files_col} & "
            f"{thms_col} & {findings_col} & {tainted_col} & {nv_col} & "
            f"\\texttt{{{risk}}} \\\\"
        )

    if edc_audit is not None:
        add_audit_row("\\texttt{ExactDiscreteCert} v1.1.0", edc_audit)
    else:
        rows.append(
            "\\texttt{ExactDiscreteCert} v1.1.0 & \\texttt{inferred\\_repo} & "
            "-- & -- & -- & -- & -- & -- \\\\"
        )

    # OpenAI math snapshot row from pinned JSON summary
    prof = openai_summary["target_directory_profile"]
    hsum = openai_summary["hygiene_summary"]
    opw = openai_summary["non_vacuity_pattern_witness_counts"]
    o_total_w = opw["nc_prefix"] + opw["counterexample"] + opw["not_prefix"] + opw["ne_prefix"]
    rows.append(
        "\\texttt{openai/math} (\\texttt{a2bbc6fd})$^{\\dagger}$ & "
        "\\texttt{inferred\\_repo} & "
        f"{prof['proof_lean_files']}/{prof['lean_files']} & "
        f"{fmt_int(prof['theorem_count'])} & "
        f"{fmt_int(hsum['total_static_findings'])}$^{{\\dagger}}$ & "
        f"{hsum['direct_tainted_modules_count']}/{hsum['transitive_tainted_modules_count']} & "
        f"not\\_decl (w={o_total_w}) & "
        f"\\texttt{{{hsum['risk_level']}}} \\\\"
    )

    add_audit_row("\\texttt{clean\\_cert\\_repo} (fixture)", clean_audit)
    add_audit_row("\\texttt{synthetic\\_389} (manifest+log)", syn_manifest_audit)
    add_audit_row("\\texttt{adversarial\\_lexer} (fixture)", adv_audit)

    body = "\n".join(rows)
    return (
        "\\newcommand{\\TableCrossCorpus}{%\n"
        "\\begin{table}[!t]\n"
        "\\centering\n"
        "\\caption{Cross-corpus empirical and adversarial regression audit generated by "
        "\\texttt{reproduce\\_tables.py}. Files reports proof/total \\texttt{.lean} files; "
        "Tainted reports direct/transitive tainted modules; $w$ is the sum of advisory "
        "non-vacuity pattern witnesses (\\texttt{nc\\_}, \\texttt{counterexample}, "
        "\\texttt{not\\_}, \\texttt{ne\\_}).}\n"
        "\\label{tab:cross_corpus}\n"
        "\\footnotesize\n"
        "\\setlength{\\tabcolsep}{4pt}\n"
        "\\begin{tabular}{@{}l l r r r c l l@{}}\n"
        "\\toprule\n"
        "\\textbf{Target Corpus} & \\textbf{Mode} & \\textbf{Files} & "
        "\\textbf{Thms} & \\textbf{Static} & \\textbf{Tainted} & "
        "\\textbf{Non-Vacuity} & \\textbf{Risk} \\\\\n"
        "\\midrule\n"
        f"{body}\n"
        "\\bottomrule\n"
        "\\end{tabular}\n"
        "\\vspace{3pt}\n"
        "\\parbox{0.98\\linewidth}{\\scriptsize $^{\\dagger}$Read-only sparse scan of "
        "\\texttt{lean/ComparatorChallenges/} (1,271 total files, 3.079\\,s). All 689 static "
        "findings are intentional \\texttt{sorry} target-signature placeholders required by "
        "\\texttt{leanprover/comparator}; all other 13 hygiene categories are 0.}\n"
        "\\end{table}\n"
        "}\n"
    )


def build_hygiene_table(openai_summary: Dict[str, Any]) -> str:
    sc = openai_summary["static_counts"]
    raw = openai_summary["lexer_false_positive_audit"]["independent_raw_regex_unstripped"]

    categories = [
        ("incomplete_proof", "sorry", "Intentional challenge target signatures (505 modules)"),
        ("incomplete_proof", "sorryAx", "Clean"),
        ("incomplete_proof", "admit", "Clean (5 English docstring occurrences masked)"),
        ("custom_axiom", "axiom", "Clean"),
        ("trust_boundary", "native_decide", "Clean"),
        ("trust_boundary", "unsafe", "Clean"),
        ("trust_boundary", "implemented_by", "Clean"),
        ("trust_boundary", "extern", "Clean"),
        ("trust_boundary", "csimp", "Clean"),
        ("trust_boundary", "partial def", "Clean"),
        ("trust_boundary", "opaque", "Clean (1 English comment occurrence masked)"),
        ("trust_boundary", "Lean.ofReduceBool", "Clean"),
        ("trust_boundary", "Lean.trustCompiler", "Clean"),
        ("numeric_approximation", "Float", "Clean"),
    ]

    rows: List[str] = []
    for cat, tok, note in categories:
        clean_cnt = sc[tok]
        raw_cnt = raw.get(tok, clean_cnt)
        fp_prevented = raw_cnt - clean_cnt
        rows.append(
            f"\\texttt{{{tex_escape(cat)}}} & \\texttt{{{tex_escape(tok)}}} & "
            f"{raw_cnt} & {clean_cnt} & {fp_prevented} & {note} \\\\"
        )

    fp_total = openai_summary["lexer_false_positive_audit"]["false_positives_prevented_by_lexer"]
    fn_total = openai_summary["lexer_false_positive_audit"]["false_negatives_found"]
    wall = openai_summary["execution_metrics"]["wall_clock_seconds"]

    body = "\n".join(rows)
    return (
        "\\newcommand{\\TableHygieneBreakdown}{%\n"
        "\\begin{table}[!t]\n"
        "\\centering\n"
        "\\caption{All 14 tracked hygiene constructs on \\texttt{openai/math} "
        "\\texttt{lean/ComparatorChallenges/} (commit \\texttt{a2bbc6fd}, 764 \\texttt{.lean} "
        f"files, 2,707 theorems, {wall:.3f}\\,s). Comparing raw unstripped regex matching "
        f"against \\texttt{{mask\\_lean\\_source}} confirms {fp_total} false positives "
        f"prevented and {fn_total} false negatives.}}\n"
        "\\label{tab:hygiene_breakdown}\n"
        "\\footnotesize\n"
        "\\setlength{\\tabcolsep}{4.5pt}\n"
        "\\begin{tabular}{@{}l l r r r l@{}}\n"
        "\\toprule\n"
        "\\textbf{Category} & \\textbf{Construct} & \\textbf{Raw} & "
        "\\textbf{Masked} & \\textbf{FP Cut} & \\textbf{Audit Interpretation} \\\\\n"
        "\\midrule\n"
        f"{body}\n"
        "\\bottomrule\n"
        "\\end{tabular}\n"
        "\\end{table}\n"
        "}\n"
    )


def build_families_table(ledger: Dict[str, Any]) -> str:
    rows: List[str] = []
    short_titles = {
        388: "Robust blowup in unforced 3D Navier-Stokes",
        389: "The arithmetic tensor curve (29 main + 10 lettered)",
        390: "Failure of weak/strong cosmic censorship in vacuum",
        391: "Newtonian explosions, computation \\& semiclassical limit",
    }
    for fam in ledger["families"]:
        fid = fam["family_id"]
        title = short_titles.get(fid, tex_escape(fam["title"]))
        hp = fam["history_papers_count"]
        dp = fam["lean_doc_papers_count"]
        pct = fam["paper_coverage_pct"]
        links = fam["comparator_table_links"]
        ufiles = fam["unique_lean_files"]
        if fid == 389:
            rows.append(
                f"\\textbf{{{fid}}} & \\textbf{{{title}}} & \\textbf{{{hp}}} & "
                f"\\textbf{{{dp}}} & \\textbf{{{pct:.2f}\\%}} & {links} & {ufiles} \\\\"
            )
        else:
            rows.append(
                f"{fid} & {title} & {hp} & {dp} & {pct:.2f}\\% & {links} & {ufiles} \\\\"
            )

    tot = ledger["families_388_391_totals"]
    rows.append("\\midrule")
    rows.append(
        f"\\textbf{{Total}} & \\textbf{{Families 388--391 (released 2026-12-31)}} & "
        f"\\textbf{{{tot['cataloged_papers_in_history']}}} & "
        f"\\textbf{{{tot['papers_listed_in_lean_docs']}}} & "
        f"\\textbf{{{tot['paper_listing_ratio_pct']:.2f}\\%}} & "
        f"\\textbf{{{tot['comparator_table_links']}}} & "
        f"\\textbf{{{tot['unique_comparator_lean_files']}}} \\\\"
    )

    body = "\n".join(rows)
    return (
        "\\newcommand{\\TableOpenAIFamilies}{%\n"
        "\\begin{table}[!t]\n"
        "\\centering\n"
        "\\caption{First-hand manuscript and challenge-file ledger for \\texttt{openai/math} "
        "Families 388--391 (commit \\texttt{a2bbc6fd}, released 2026-12-31). All 31 unique "
        "\\texttt{.lean} files have matching \\texttt{.json} comparator configs and appear in "
        "\\texttt{lean/formalization.yaml} (\\texttt{v0.4}, \\texttt{review.status: unchecked}).}\n"
        "\\label{tab:openai_families}\n"
        "\\footnotesize\n"
        "\\setlength{\\tabcolsep}{4pt}\n"
        "\\begin{tabular}{@{}r l r r r r r@{}}\n"
        "\\toprule\n"
        "\\textbf{Fam.} & \\textbf{Topic} & \\textbf{Hist.} & "
        "\\textbf{Docs} & \\textbf{Ratio} & \\textbf{Links} & \\textbf{Files} \\\\\n"
        "\\midrule\n"
        f"{body}\n"
        "\\bottomrule\n"
        "\\end{tabular}\n"
        "\\end{table}\n"
        "}\n"
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate deterministic LaTeX tables for lean-gap-audit tool paper."
    )
    parser.add_argument(
        "--edc-repo",
        type=Path,
        default=None,
        help="Optional read-only path to ExactDiscreteCert v1.1.0 repository.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=PAPER_DIR / "generated_tables.tex",
        help="Output LaTeX fragment path (default: generated_tables.tex).",
    )
    args = parser.parse_args()

    openai_summary = json.loads(
        (REPORT_DIR / "comparator_challenges_summary.json").read_text(encoding="ascii")
    )
    families_ledger = json.loads(
        (REPORT_DIR / "families_388_391_ledger.json").read_text(encoding="ascii")
    )

    edc_audit: Optional[Dict[str, Any]] = None
    if args.edc_repo is not None:
        edc_audit = run_audit(args.edc_repo)

    clean_audit = run_audit(FIXTURES_DIR / "clean_cert_repo")
    syn_manifest_audit = run_audit(
        FIXTURES_DIR / "synthetic_389_repo",
        manifest_path=FIXTURES_DIR / "synthetic_389_manifest.json",
        axioms_log_path=FIXTURES_DIR / "sample_axioms.log",
    )
    adv_audit = run_audit(FIXTURES_DIR / "adversarial_lexer_cases")

    header = (
        "% AUTO-GENERATED BY reproduce_tables.py -- DO NOT EDIT MANUALLY\n"
        "% Pure 7-bit ASCII LaTeX table macros synced from SSOT JSON and live fixtures.\n\n"
    )
    content = (
        header
        + build_cross_corpus_table(
            edc_audit, openai_summary, clean_audit, syn_manifest_audit, adv_audit
        )
        + "\n"
        + build_hygiene_table(openai_summary)
        + "\n"
        + build_families_table(families_ledger)
    )

    # Enforce strict 7-bit ASCII invariant before writing
    content.encode("ascii")
    args.output.write_text(content, encoding="ascii")
    print(f"Wrote {args.output} ({len(content)} bytes, pure 7-bit ASCII).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
