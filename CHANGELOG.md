# Changelog

All dates are UTC. Entries already in a ledger keep the classification of the version that wrote them.

## 0.6.0 (2026-12-13)

- Classify an AWS caller ARN ending in `:root` as `root`, and add an "AWS identity types" line to the report summary.
- Document what the ledger stores: the AWS profile name, allowlisted backend settings such as the S3 bucket and key, and with `--sts` the account ID and caller ARN.

## 0.5.0 (2026-12-13)

- `verify`, `query`, `export` and `report` now fail with an error when the ledger file does not exist, instead of reporting an empty ledger as OK.

## 0.4.0 (2026-12-13)

- Add `report`: a Markdown evidence report for a date window and component, with one CycloneDX file per matching run.
- Add a GitHub Actions demo workflow.

## 0.3.0 (2026-12-13)

- Lock file state now compares the working file against HEAD, so `committed`, `modified` and `deleted` are distinguished.
- A project with a `.terraform` directory and no backend record is labelled `local`.

## 0.2.0 (2026-12-13)

- Fix a staged but uncommitted lock file being reported as tracked. States are now `committed`, `staged`, `untracked` and `no_repo`.

## 0.1.0 (2026-12-13)

- First version: `run`, `record`, `query`, `verify` and `export`, with a hash chained JSON Lines ledger and CycloneDX 1.5 export.
