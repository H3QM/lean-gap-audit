/-
Adversarial lexer test cases:
/- nested comment containing sorry and axiom and native_decide -/
still inside outer block comment: sorry admit unsafe
-/

-- single line comment with sorry and Lean.ofReduceBool

def quoteChar : Char := '"'
def escapedQuoteChar : Char := '\''
def escapedNewlineChar : Char := '\n'

def rawLiteralOne : String := r#"sorry axiom native_decide Float"#
def rawLiteralTwo : String := r##"sorry "# still raw axiom "##
def normalStr : String := "sorry \"admit\" unsafe"

-- Interpolation: literal text is masked, expression inside { } is scanned!
def interpDirty : String := s!"value={sorry}"

theorem admit_case : True := by
  admit

@[csimp]
theorem csimp_case : True := trivial

partial def partial_case (n : Nat) : Nat := partial_case n

opaque opaque_case : Nat

def compiler_ref : String :=
  let _ := Lean.trustCompiler
  "ok"
