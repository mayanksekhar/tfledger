# Terraform execution evidence report

Generated 2026-12-13T14:56:45Z by tfledger 0.5.0

- Filter: component=hashicorp/aws
- Ledger: 2 entries, chain intact, head `ec763a68b029d568a7d055acc08a53ede208a18d96d90c17a0079fb3b2ebed2b`
- Runs matched: 2

## Summary

- Matching components: hashicorp/aws 6.75.0: 2
- Run systems: github_actions: 2
- Lock file state at run time: untracked: 2
- AWS credential kinds: default_chain_or_none: 2
- Runs that did not exit 0: 0
- Runs with a provider on disk that is not in the lock file: 0
- Providers with signing other than HashiCorp: none

## Runs

| Started (UTC) | System | Command | Exit | Terraform | Matching providers | Credentials | Lock file | Backend | Run |
|---|---|---|---|---|---|---|---|---|---|
| 2026-12-13T14:56:36Z | github_actions | terraform init | 0 | 1.17.3 | aws@6.75.0 | default_chain_or_none | untracked | local | 7e041696 |
| 2026-12-13T14:56:42Z | github_actions | terraform plan | 0 | 1.17.3 | aws@6.75.0 | default_chain_or_none | untracked | local | 992f640c |

## Evidence per run

### 7e041696 at 2026-12-13T14:56:36Z

- Command: `terraform init`, exit 0
- Terraform: 1.17.3, binary sha256 `1adb12a74e822f9e41db5716c1b07e361bd488aaf984d5bb6b315ec07b2b7525`, path `/home/runner/work/_temp/de0b455f-3cef-4586-9723-3decaaca1a20/terraform`
- Context: actor=mayanksekhar, attempt=1, os=Linux x86_64, ref=refs/heads/main, repository=mayanksekhar/tfledger, run_id=49124514706, runner_environment=github-hosted, runner_name=GitHub Actions 1000000390, sha=a5ba33759fb79a6ab5944252157a15d9e09cd59d, system=github_actions, workflow=ledger-demo
- Credentials: default_chain_or_none; HCP token variables: none; HCP login file: no
- Lock file: untracked, sha256 `947c149cc074cf333b37f9bd9e9472ed518da47fd14bd68f708df9fe707fa3ff`
- Ledger entry hash: `d47aa0b0c91018a6e12f97efe0ff876ce4d518214b867f2f26c0a799e064bf03`

| Provider | Version | Binary sha256 | In lock file | Signing |
|---|---|---|---|---|
| registry.terraform.io/hashicorp/aws | 6.75.0 | `743d18c03719979d287444fe13867658d909f9d02c615a4571d06eb9f88cf5ec` | yes | signed by HashiCorp |

### 992f640c at 2026-12-13T14:56:42Z

- Command: `terraform plan`, exit 0
- Terraform: 1.17.3, binary sha256 `1adb12a74e822f9e41db5716c1b07e361bd488aaf984d5bb6b315ec07b2b7525`, path `/home/runner/work/_temp/de0b455f-3cef-4586-9723-3decaaca1a20/terraform`
- Context: actor=mayanksekhar, attempt=1, os=Linux x86_64, ref=refs/heads/main, repository=mayanksekhar/tfledger, run_id=49124514706, runner_environment=github-hosted, runner_name=GitHub Actions 1000000390, sha=a5ba33759fb79a6ab5944252157a15d9e09cd59d, system=github_actions, workflow=ledger-demo
- Credentials: default_chain_or_none; HCP token variables: none; HCP login file: no
- Lock file: untracked, sha256 `947c149cc074cf333b37f9bd9e9472ed518da47fd14bd68f708df9fe707fa3ff`
- Ledger entry hash: `ec763a68b029d568a7d055acc08a53ede208a18d96d90c17a0079fb3b2ebed2b`

| Provider | Version | Binary sha256 | In lock file | Signing |
|---|---|---|---|---|
| registry.terraform.io/hashicorp/aws | 6.75.0 | `743d18c03719979d287444fe13867658d909f9d02c615a4571d06eb9f88cf5ec` | yes | not captured |

## Integrity and limits

- The hash chain was verified over the whole ledger. Record the head hash somewhere outside the ledger file, because removing entries from the end of the file is not detectable without it.
- Only runs made through tfledger are recorded. Runs outside it are invisible to this report.
- Binary hashes are of the files on disk when the run was recorded. Signing lines are as printed by terraform init, and only runs of init capture them.
- The ledger is evidence of what the tool observed, not proof that a binary was free of defects.
