# Integration test against the local emulator: `terraform test` applies, asserts, then destroys.
run "complete" {
  command = apply

  assert {
    condition     = output.namespace == "modtest.local"
    error_message = "service discovery namespace is wrong"
  }
  assert {
    condition     = length(output.db_address) > 0 && length(output.cache_address) > 0
    error_message = "database or cache endpoint missing"
  }
  assert {
    condition     = length(output.secret_arns) == 2
    error_message = "expected 2 secrets (generated + composed)"
  }
}
