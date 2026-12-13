# 0001: Hash chain, not signatures

Status: accepted. Date: 2026-12-13.

## Context

The ledger has to show that entries were not edited after the run. Signing entries needs key management that most CI runners do not have, and the Python standard library has no signing primitives. tfledger is meant to stay a single file with no dependencies, so that it can be read and reviewed in one sitting.

## Decision

Each entry carries the hash of the previous entry in `prev` and its own `hash`, a SHA-256 over the canonical JSON of the entry without its `hash` field. `verify` recomputes the chain from the start.

## Consequences

- An edited entry or a deletion in the middle is detected, and `verify` names the first broken entry.
- Removing entries from the end is not detected, and neither is a whole ledger rebuilt with a valid chain by someone with write access.
- The mitigation is outside the file: keep the head hash that `verify` prints in a place the writer cannot change, such as CI logs or retained artifacts.
- Signing the head hash, or anchoring it in a transparency log, is not implemented. Either could be added without changing the entry format.
