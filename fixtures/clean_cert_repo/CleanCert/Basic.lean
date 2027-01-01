/-
Clean repository negative control.
Comments mentioning sorry, admit, axiom, and native_decide must not trigger findings.
-/

namespace CleanCert

def quoteDoc : String := "sorry axiom Float unsafe"

theorem add_zero_right (n : Nat) : n + 0 = n := by
  exact Nat.add_zero n

theorem nc_zero_ne_one : (0 : Nat) != 1 := by
  decide

end CleanCert
