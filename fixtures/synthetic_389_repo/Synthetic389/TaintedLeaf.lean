/-
Synthetic reference to retracted artifact PAPER-RET-017.
-/

namespace Synthetic389

axiom synthetic_postulate : Prop

theorem tainted_lemma (n : Int) : n = n := by
  admit

theorem tainted_sorry_ax : True := sorryAx True false

theorem native_check : (2 + 2 = 4) := by
  native_decide

end Synthetic389
