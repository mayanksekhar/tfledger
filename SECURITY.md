# Security policy

## Supported versions

tfledger is early. Only the latest version on the `main` branch is supported.

## Reporting a vulnerability

Use GitHub private vulnerability reporting on this repository: open the Security tab and choose "Report a vulnerability". Please do not open a public issue for a security problem.

Include the tfledger version, what you did, what you expected and what happened. Reports are handled on a best effort basis. Coordinated disclosure is welcome, and credit is given if you want it.

## In scope

- A way to alter, remove or forge ledger entries that `verify` does not detect, beyond the limits already listed in `docs/threat-model.md`.
- A secret value (a key, token, variable value or backend setting) written to the ledger, a report or an export.
- Command, path or content injection through arguments, environment variables, lock files or ledger content.
- Wrong evidence: a hash, version or signing status recorded or reported incorrectly.

## Out of scope

- The limits documented in `docs/threat-model.md`, such as tail truncation of the ledger or a ledger rewritten by someone with write access.
- Vulnerabilities in Terraform, in providers, in GitHub or in other tools tfledger calls.
- Attacks that need a host or CI runner that is already compromised.
