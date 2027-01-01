"""Unit tests for lean_gap_audit.scanner and markdown_docs adapter."""

from __future__ import annotations

import pathlib
import tempfile
import unittest

from lean_gap_audit.adapters.markdown_docs import scan_markdown_docs
from lean_gap_audit.scanner import ALL_HYGIENE_TOKENS, scan_repository

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
FIXTURES_DIR = REPO_ROOT / "fixtures"


class TestScannerHygiene(unittest.TestCase):
    def test_detects_all_14_hygiene_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            lean_file = root / "AllTokens.lean"
            lean_file.write_text(
                "\n".join(
                    [
                        "axiom ax1 : Prop",
                        "theorem t1 : True := by sorry",
                        "theorem t2 : True := sorryAx True false",
                        "theorem t3 : True := by admit",
                        "theorem t4 : (1 = 1) := by native_decide",
                        "unsafe def u1 : Nat := 0",
                        "@[implemented_by u1] def i1 : Nat := 0",
                        '@[extern "c_fn"] opaque e1 : Nat',
                        "@[csimp] theorem c1 : True := trivial",
                        "partial def p1 (n : Nat) : Nat := p1 n",
                        "def b1 := Lean.ofReduceBool",
                        "def b2 := Lean.trustCompiler",
                        "def f1 (x : Float) := x",
                    ]
                )
                + "\n",
                encoding="ascii",
            )
            res = scan_repository(root)
            for tok in ALL_HYGIENE_TOKENS:
                self.assertEqual(res.static_counts[tok], 1, f"expected count=1 for {tok}")

    def test_word_boundary_prevents_substring_false_positives(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / "SafeNames.lean").write_text(
                "\n".join(
                    [
                        "theorem sorry_free_check : True := trivial",
                        "theorem axiom_like_name : True := trivial",
                        "def admitted_value : Nat := 1",
                        "def FloatArrayLen : Nat := 0",
                        "def unsafe_name : Nat := 2",
                    ]
                )
                + "\n",
                encoding="ascii",
            )
            res = scan_repository(root)
            self.assertEqual(len(res.findings), 0)

    def test_separates_proof_and_root_or_config_files(self) -> None:
        res = scan_repository(FIXTURES_DIR / "clean_cert_repo")
        self.assertEqual(len(res.proof_lean_files), 2)
        self.assertEqual(len(res.root_or_config_lean_files), 2)
        self.assertIn("lakefile.lean", res.root_or_config_lean_files)
        self.assertIn("CleanCert.lean", res.root_or_config_lean_files)
        self.assertEqual(res.theorem_count, 3)

    def test_namespace_qualified_declaration_extraction(self) -> None:
        res = scan_repository(FIXTURES_DIR / "synthetic_389_repo")
        qual_names = {d.qualified_name for d in res.declarations}
        self.assertIn("Synthetic389.core_identity", qual_names)
        self.assertIn("Synthetic389.narrowed_bound_thm", qual_names)
        self.assertIn("Synthetic389.tainted_lemma", qual_names)

    def test_transitive_taint_propagation_three_hops(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / "A.lean").write_text("theorem a : True := by sorry\n", encoding="ascii")
            (root / "B.lean").write_text("import A\ntheorem b : True := trivial\n", encoding="ascii")
            (root / "C.lean").write_text("import B\ntheorem c : True := trivial\n", encoding="ascii")
            (root / "D.lean").write_text("theorem d : True := trivial\n", encoding="ascii")
            res = scan_repository(root)
            self.assertEqual(res.direct_tainted_modules, ["A"])
            self.assertEqual(res.transitive_tainted_modules, ["B", "C"])

    def test_float_does_not_taint_import_graph(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / "Num.lean").write_text("def x (v : Float) : Float := v\n", encoding="ascii")
            (root / "Use.lean").write_text("import Num\ntheorem ok : True := trivial\n", encoding="ascii")
            res = scan_repository(root)
            self.assertEqual(res.static_counts["Float"], 2)
            self.assertEqual(res.direct_tainted_modules, [])
            self.assertEqual(res.transitive_tainted_modules, [])

    def test_external_imports_not_flagged_as_dangling(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / "Ext.lean").write_text(
                "\n".join(
                    [
                        "import Init",
                        "import Std.Data.HashMap",
                        "import Mathlib.Tactic",
                        "import Lean",
                        "theorem ext_ok : True := trivial",
                    ]
                )
                + "\n",
                encoding="ascii",
            )
            res = scan_repository(root)
            self.assertEqual(res.dangling_imports, [])

    def test_local_dangling_import_detected_and_lake_require_respected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / "lakefile.toml").write_text(
                'name = "Demo"\n\n[[require]]\nname = "ExternalDep"\n',
                encoding="ascii",
            )
            (root / "Main.lean").write_text(
                "import ExternalDep.Core\nimport Demo.MissingFile\ntheorem m : True := trivial\n",
                encoding="ascii",
            )
            res = scan_repository(root)
            self.assertEqual(len(res.dangling_imports), 1)
            self.assertEqual(res.dangling_imports[0].missing_module, "Demo.MissingFile")

    def test_adversarial_lexer_fixture_exact_counts(self) -> None:
        res = scan_repository(FIXTURES_DIR / "adversarial_lexer_cases")
        self.assertEqual(res.static_counts["sorry"], 1)
        self.assertEqual(res.static_counts["admit"], 1)
        self.assertEqual(res.static_counts["csimp"], 1)
        self.assertEqual(res.static_counts["partial def"], 1)
        self.assertEqual(res.static_counts["opaque"], 1)
        self.assertEqual(res.static_counts["Lean.trustCompiler"], 1)
        self.assertEqual(res.static_counts["axiom"], 0)
        self.assertEqual(res.static_counts["native_decide"], 0)
        self.assertEqual(res.static_counts["Float"], 0)
        self.assertEqual(res.direct_tainted_modules, ["DirtyHelper"])
        self.assertEqual(res.transitive_tainted_modules, ["Main"])

    def test_markdown_docs_blueprint_ref_scanner(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            docs = root / "docs"
            docs.mkdir()
            (docs / "plan.md").write_text(
                "See `Pkg.Main.thm1` and \\lean{Pkg.Main.thm2, Pkg.Sub.lem1}.\n",
                encoding="ascii",
            )
            inv = scan_markdown_docs(root)
            self.assertEqual(inv.markdown_files, ["docs/plan.md"])
            self.assertEqual(inv.blueprint_lean_refs, ["Pkg.Main.thm2", "Pkg.Sub.lem1"])
            self.assertEqual(inv.markdown_qualified_refs, ["Pkg.Main.thm1"])


if __name__ == "__main__":
    unittest.main()
