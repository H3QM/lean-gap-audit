"""Unit tests for lean_gap_audit.lexer (P0-1 sound Lean 4 lexical masker)."""

from __future__ import annotations

import unittest

from lean_gap_audit.lexer import mask_lean_source


class TestLeanLexer(unittest.TestCase):
    def test_preserves_length_and_line_numbers(self) -> None:
        src = (
            "-- comment sorry\n"
            "theorem a : True := trivial\n"
            "/- block\n"
            "   sorry\n"
            "-/\n"
            "theorem b : True := by sorry\n"
        )
        masked = mask_lean_source(src)
        self.assertEqual(len(masked), len(src))
        self.assertEqual(masked.splitlines()[1], "theorem a : True := trivial")
        self.assertNotIn("sorry", masked.splitlines()[0])
        self.assertNotIn("sorry", masked.splitlines()[3])
        self.assertIn("sorry", masked.splitlines()[5])

    def test_single_line_comment_masked(self) -> None:
        src = "def x := 1 -- sorry admit axiom unsafe\ndef y := 2\n"
        masked = mask_lean_source(src)
        self.assertNotIn("sorry", masked)
        self.assertNotIn("admit", masked)
        self.assertIn("def x := 1", masked)
        self.assertIn("def y := 2", masked)

    def test_nested_block_comments_masked(self) -> None:
        src = "/- outer /- inner sorry -/ still outer axiom -/\ntheorem ok : True := trivial\n"
        masked = mask_lean_source(src)
        self.assertNotIn("sorry", masked)
        self.assertNotIn("axiom", masked)
        self.assertIn("theorem ok : True := trivial", masked)

    def test_char_literal_double_quote_does_not_open_string(self) -> None:
        src = "def quoteChar : Char := '\"'\ntheorem hit : True := by sorry\n"
        masked = mask_lean_source(src)
        self.assertEqual(len(masked), len(src))
        self.assertIn("theorem hit : True := by sorry", masked)

    def test_char_literal_escapes_and_unicode(self) -> None:
        src = (
            "def c1 : Char := '\\''\n"
            "def c2 : Char := '\\n'\n"
            "def c3 : Char := '\\x41'\n"
            "def c4 : Char := '\\u{1F600}'\n"
            "theorem tail : True := by admit\n"
        )
        masked = mask_lean_source(src)
        self.assertEqual(len(masked), len(src))
        self.assertIn("theorem tail : True := by admit", masked)

    def test_identifier_prime_not_misread_as_char_literal(self) -> None:
        src = "theorem foo' (x' : Nat) : x' = x' := rfl\n"
        masked = mask_lean_source(src)
        self.assertEqual(masked, src)

    def test_normal_string_with_escaped_quotes_masked(self) -> None:
        src = 'def s := "sorry \\"admit\\" axiom"\ntheorem ok : True := trivial\n'
        masked = mask_lean_source(src)
        self.assertNotIn("sorry", masked)
        self.assertNotIn("admit", masked)
        self.assertNotIn("axiom", masked)
        self.assertIn("theorem ok : True := trivial", masked)

    def test_raw_strings_with_multiple_hashes_masked(self) -> None:
        src = (
            'def r1 := r#"sorry axiom native_decide"#\n'
            'def r2 := r##"sorry "# still raw admit "##\n'
            "theorem after_raw : True := by sorry\n"
        )
        masked = mask_lean_source(src)
        self.assertEqual(len(masked), len(src))
        self.assertNotIn("axiom", masked)
        self.assertNotIn("admit", masked)
        self.assertEqual(masked.count("sorry"), 1)

    def test_interpolated_string_masks_literal_keeps_nested_expr(self) -> None:
        src = 'def msg := s!"sorry literal { { x := sorry } } admit literal"\n'
        masked = mask_lean_source(src)
        self.assertEqual(len(masked), len(src))
        self.assertNotIn("admit", masked)
        self.assertEqual(masked.count("sorry"), 1)

    def test_guillemet_identifier_does_not_start_comment(self) -> None:
        g_open = "\u00ab"
        g_close = "\u00bb"
        src = f"def {g_open}a -- b{g_close} : Nat := 1\ntheorem hit : True := by sorry\n"
        masked = mask_lean_source(src)
        self.assertEqual(len(masked), len(src))
        self.assertIn("theorem hit : True := by sorry", masked)


if __name__ == "__main__":
    unittest.main()
