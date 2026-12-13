# Threat model

## Purpose

After an upstream incident (a compromised registry, provider release, CI image or vendor service), answer which of your Terraform runs fetched or executed the affected component, and when, with evidence that was not edited afterwards.

The reader is a security or audit reviewer who receives the ledger or a report and needs to know whether to trust it.

## Assumptions

- The machine running `tfledger run` is not compromised at the time of the run, and neither are Python or `tfledger.py` itself.
- The `terraform` found on the PATH is the one you meant to run. tfledger records its hash but does not judge it.
- The system clock is roughly correct. Timestamps come from the local clock and are not trusted time.
- If you need to detect truncation or a full rewrite of the ledger, you keep the head hash printed by `verify` somewhere the ledger writer cannot edit.

## What is recorded and where it comes from

| Fact | Source |
|---|---|
| Terraform binary hash | The binary on the PATH, hashed after the command finishes |
| Provider versions and hashes | `.terraform.lock.hcl` |
| Provider binary hashes | Files under `.terraform/providers`, hashed after the command finishes |
| Signing status | Lines printed by `terraform init`, parsed |
| Lock file state | Git, compared against HEAD |
| Backend | The backend block in `.terraform/terraform.tfstate`, allowlisted keys only |
| Credential class | Environment variables and file presence, plus the account ID and caller ARN if `--sts` is used |
| Context | CI environment variables, or the local user and host on a workstation |

The full output of `terraform init` is parsed and not stored.

## Threats

| Threat | Covered | Notes |
|---|---|---|
| An entry in the middle is edited or deleted | Yes | `verify` fails and names the first broken entry. |
| Entries are removed from the end | No | The remaining chain is still valid. Store the head hash elsewhere to detect it. |
| The whole ledger is regenerated with a valid chain | No | The chain is not signed. Someone with write access can rebuild it. Store the head hash and the CI artifacts where the writer cannot change them. |
| A modified `tfledger.py` is used | No | Treat the tool like any other CI dependency: pin it and review changes. |
| A provider or binary misbehaves while the command runs | No | tfledger measures after the command finishes. It is evidence, not enforcement, and a hostile provider can influence what is measured. |
| Terraform runs outside the wrapper | No | Those runs are invisible. Reconciling against CloudTrail is planned. |
| Secrets end up in the ledger | Mostly | Only credential classes, the AWS profile name and variable names are stored. `-var` and `-backend-config` values are redacted, backend keys are allowlisted, and `init` output is not kept. Other arguments are stored as typed. |
| Two writers append at the same time | Yes, on POSIX | Appends take an exclusive file lock and are flushed to disk. Without `fcntl` there is no lock. |
| The ledger is read as a safety certificate | By design | Reports state facts. "Signed by HashiCorp" is what Terraform printed. A signed provider can still be bad. |

## Data the ledger holds

Backend settings such as the bucket and key names, and the AWS profile name, are stored. With `--sts`, the AWS account ID and caller ARN are stored too. Workstation entries include the local user name and host name. CI entries include the repository, actor, commit and run identifiers. Command arguments other than redacted values are stored. Treat the ledger and reports as internal, and scrub them before sharing outside your organization. The ledger directory is created with mode 0700 when it does not exist, and the file itself follows the process umask.

## Out of scope

Detecting malicious provider behavior, scanning for vulnerabilities, drift detection and policy enforcement.

## Gaps that would raise assurance

Not implemented: signing the head hash, or anchoring it in a transparency log. Either would address a ledger that is rewritten by someone with write access. Reconciling with CloudTrail is planned and would address runs outside the wrapper.
