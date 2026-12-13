# tfledger

When an upstream goes wrong, answer "which of our runs used it?" in one command.

tfledger wraps `terraform` and records, for every run, what was actually fetched and executed: the Terraform binary hash, the provider versions and binary hashes on disk, the signing status Terraform reported, the state of the lock file, the class of credentials in use, and the CI context. Entries go into an append only, hash chained ledger that you can query by date and component, and export as CycloneDX evidence.

Not affiliated with or endorsed by HashiCorp. Terraform is a trademark of HashiCorp.

## Why

When a registry, a provider release, a CI image or a vendor service is compromised, the first question is which of your runs touched it, and when. Git history shows what you intended to run. Terraform state shows what exists. Neither records what each run actually downloaded and executed. tfledger records that at run time.

It is not drift detection and it is not a vulnerability scanner. It records facts and does not judge them.

## Quick start

Requires Python 3 (standard library only) and Terraform on the PATH. The tool is a single file.

```
python3 tfledger.py run -- terraform init
python3 tfledger.py run -- terraform plan
python3 tfledger.py verify
python3 tfledger.py query --since 2026-01-01 --component hashicorp/aws
python3 tfledger.py report --component hashicorp/aws --out report.md --cdx-dir cdx
```

The ledger is written to `~/.tfledger/ledger.jsonl` by default. Use `--ledger PATH` on a subcommand, or set `TFLEDGER_FILE`, to choose another file.

## Commands

| Command | What it does |
|---|---|
| `run [--sts] [--workdir DIR] -- terraform ...` | Runs Terraform and appends one entry. `--sts` also records `aws sts get-caller-identity`. |
| `record` | Appends a snapshot of the working directory without running Terraform. |
| `query` | Lists runs. Filters: `--since`, `--until`, `--component`, `--version`, `--json`. |
| `verify` | Recomputes the hash chain. Exits non zero if it is broken or the file is missing. |
| `export [--id ID]` | Prints a CycloneDX 1.5 JSON document for one run to stdout. Default is the latest run. |
| `report` | Writes a Markdown evidence report and one CycloneDX file per matching run. |

## What an entry records

- The Terraform binary path, version and SHA-256.
- Providers resolved in `.terraform.lock.hcl`: version, constraints and the `h1:` and `zh:` hashes.
- The SHA-256 of the provider binaries actually on disk under `.terraform/providers`, and any provider on disk that is not in the lock file.
- The signing line Terraform printed for each provider installed during `init`.
- The lock file state at run time: `committed`, `modified`, `staged`, `untracked`, `deleted` or `no_repo`.
- The backend type and an allowlisted subset of its configuration, such as the S3 bucket, key and region.
- The credential class: OIDC web identity, static IAM user key, temporary session key, named profile, or default chain. The profile name is stored when `AWS_PROFILE` is set. Key and token values are never stored. With `--sts`, the AWS account ID, the caller ARN and its type (`root`, `iam_user`, `sso_role`, `assumed_role` or `other`) are also recorded.
- The names, never the values, of `TF_TOKEN_*`, `TF_CLOUD_*` and `TFE_*` environment variables, and whether a Terraform login file exists.
- CI context for GitHub Actions and GitLab CI (repository, commit, run ID, runner type), or `workstation`.

Values passed with `-var` and `-backend-config` are replaced with `[redacted]` before anything is written.

## Ledger format

JSON Lines, one entry per line. Each entry holds the hash of the previous entry in `prev` and its own `hash`, a SHA-256 over the canonical JSON of the entry without its `hash` field. Editing or removing an entry in the middle of the file breaks the chain and `verify` reports where.

## Using it in CI

```yaml
- uses: hashicorp/setup-terraform@v3
  with:
    terraform_wrapper: false
- run: |
    python3 tfledger.py run -- terraform init
    python3 tfledger.py run -- terraform plan
  env:
    TFLEDGER_FILE: ${{ github.workspace }}/out/ledger.jsonl
- run: python3 tfledger.py report --out out/report.md --cdx-dir out/cdx
- uses: actions/upload-artifact@v4
  with:
    name: ledger-evidence
    path: out/
```

Set `terraform_wrapper: false` so the setup action does not wrap the binary a second time. A complete workflow is in `.github/workflows/ledger-demo.yml`, which pins every action to a commit SHA. A pin guarantees the same bytes on every run. It does not mean those bytes were reviewed, so read the diff before you move a pin.

## Limits

Read these before relying on it.

- Only runs that go through `tfledger run` or `tfledger record` are recorded. It is not an observer.
- Truncating the end of the ledger cannot be detected from the file alone. Keep the head hash from `verify` somewhere else if you need that guarantee, for example in your CI logs or a ticket.
- Signing status is what Terraform printed during `init`. tfledger does not verify signatures itself, and it does not compare the Terraform binary against HashiCorp's published checksums.
- The ledger stores facts. A signed provider can still be a bad provider, and an unsigned one can be fine.
- On GitLab CI the container image name is recorded, but not its digest. The digest appears in some runner logs but not in anything tfledger can read from inside the job.
- The GitLab CI context is collected but has not yet been tested on a real runner.
- OpenTofu support: untested.
- Tested with Terraform 1.17.3 on Linux, on a workstation, on GitHub hosted runners and with an S3 backend.

Planned: reconciling the ledger against CloudTrail, so that runs outside the wrapper become visible.

## Relation to tfjournal

[tfjournal](https://github.com/Owloops/tfjournal) is an operational journal of Terraform runs: timing, exit codes and per resource changes. tfledger answers a different question, which is what supply chain material each run fetched and executed. They are complementary and can run side by side.

## Note on SHA-256 repositories

As of December 2026, a repository created with GitHub's SHA-256 object format preview fails at `actions/checkout@v4`, because the action tries to fetch a 64 character commit ID that a standard repository cannot resolve. tfledger itself works in both formats. If you use the demo workflow, create the repository with the default SHA-1 format.

## Status

Version 0.6.0. Early, and the ledger format may change before 1.0. Design decisions are recorded in `docs/adr/`, and the threat model is in `docs/threat-model.md`.

## Contact

Questions and ideas: start a discussion or open an issue, or write to mayankshekharsingh@gmail.com. Security reports go through GitHub private vulnerability reporting, as described in `SECURITY.md`.

## License

Apache-2.0.
