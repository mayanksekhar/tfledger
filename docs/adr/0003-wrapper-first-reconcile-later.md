# 0003: Wrapper first, reconcile later

Status: accepted. Date: 2026-12-13.

## Context

Terraform has no hook interface for recording what a run fetched. The options are to wrap the command, to parse logs after the fact, or to observe the cloud provider's audit trail from outside.

## Decision

Ship the wrapper first: `tfledger run` executes the command and records what it finds, and `tfledger record` takes a snapshot without running anything. Reconciling the ledger against CloudTrail is planned and is not part of the current version.

## Consequences

- The evidence is first hand: it is measured on the machine that ran Terraform, not inferred later.
- Only runs that go through the wrapper are recorded. A run outside it is invisible until reconciliation exists.
- The wrapper has to be adopted in each pipeline and on each workstation, which is a small change but still a change.
- Measurements are taken after the command finishes, so a provider that alters files while it runs can influence what is recorded. See `docs/threat-model.md`.
