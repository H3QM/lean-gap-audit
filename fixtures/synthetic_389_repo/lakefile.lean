import Lake
open Lake DSL

package Synthetic389 where
  moreLeanArgs := #["-DautoImplicit=false"]

@[default_target]
lean_lib Synthetic389 where
  roots := #[`Synthetic389]
