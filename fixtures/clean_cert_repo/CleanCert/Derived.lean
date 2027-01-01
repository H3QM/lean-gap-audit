import CleanCert.Basic

namespace CleanCert

theorem derived_add_zero (n : Nat) : (n + 0) + 0 = n := by
  rw [add_zero_right, add_zero_right]

end CleanCert
