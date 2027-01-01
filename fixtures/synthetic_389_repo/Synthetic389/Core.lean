namespace Synthetic389

theorem core_identity (x : Int) : x + 0 = x := by
  omega

theorem nc_core_identity_counterexample : (1 : Int) + 1 != 1 := by
  decide

end Synthetic389
