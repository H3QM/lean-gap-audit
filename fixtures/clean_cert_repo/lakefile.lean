import Lake
open Lake DSL

package CleanCert where
  moreLeanArgs := #["-DautoImplicit=false"]

@[default_target]
lean_lib CleanCert where
  roots := #[`CleanCert]
