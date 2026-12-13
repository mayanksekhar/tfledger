# 0002: Parse the init output and do not store it

Status: accepted. Date: 2026-12-13.

## Context

Whether Terraform reported a provider as signed, and by whom, appears only in the output of `terraform init`. That output can also contain paths, registry details and, in a misconfigured setup, things that should never be written to disk.

## Decision

`init` output is streamed to the terminal as it arrives and also captured. tfledger parses the lines that name each installed provider, its version and its signing status, and discards the rest. Only the parsed fields are written to `installed_this_run`.

## Consequences

- Entries stay small and carry no free text from Terraform.
- Signing status is only as reliable as the pattern matched against Terraform's output text. A change in that wording between Terraform versions can make the field come back empty, so the tool has to be rechecked against each new Terraform release.
- A run where nothing was installed, for example a `plan` after an `init`, has an empty `installed_this_run`. Reports label such providers as reused and not verified in that run.
- Provider binary hashes are measured from disk on every run, so evidence exists even when the signing line is missing.
