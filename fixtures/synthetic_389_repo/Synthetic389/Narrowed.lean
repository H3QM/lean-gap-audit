namespace Synthetic389

def approx_scale (x : Float) : Float := x

theorem narrowed_bound_thm (n : Nat) (h_small : n <= 4) : n <= 4 := by
  exact h_small

end Synthetic389
