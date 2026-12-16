# A debit is visible. Where is its receipt?

Radiolaria Green · local training records · 16 December 2026 · review edition 4

A reader can see an entry for order A in a signed account summary before it has the receipt for A. Conversely, a readable reservation can still have no final outcome. These are observations from **two separate training ledgers**.

## Check the records offline

Extract the folder and run the following command with Node.js from this directory. This edition was checked with Node.js 24.24.0. It needs no packages, network access or account.

```sh
node verify.mjs
```

The verifier reads stored documents from two separately initialized runs on one Mac. Each run includes both experiments. Look for the two lines per run containing `UNKNOWN_NO_RETRY` and `B-only`, then the final line beginning `Verified stored Green training records`. To check the inventory, run `shasum -a 256 -c SHA256SUMS` or `sha256sum -c SHA256SUMS`.

### A. Readable reservation, no final result

A local training order was reserved in the game bank ledger. The ledger was reopened in another process. A read-only reconciliation request went to the Green bank component in a further process. The bank signed the following outcome.

| Field | Recorded value |
|---|---|
| Owner ledger | RESERVED |
| Response | UNKNOWN_NO_RETRY |
| Reason | RESERVATION_HAS_NO_FINAL_OUTCOME |
| Payment receipt | null |
| Debit count before and after the read | 0 → 0 |

The signed response acknowledges the unresolved state. It does not establish that a payment occurred or that the operation has been permanently closed. Only a status check was exercised. Recovery time and eventual resolution remain open.

The reader verifies the Ed25519 commitments of the request and response, their order and request references, the training policy digest and the recorded ledger equality. See [initial snapshot](run-1/pause-start.json), [reopened snapshot](run-1/pause-reopen.json) and [signed exchange](run-1/pause-status.json).

### B. Two genuine originals at the same price

In a separate print-payment experiment one local bank accepted two separately authorized orders for the same beneficiary and amount, 40 synthetic minor units each. The expected bindings were recorded before either result arrived. The observer delayed delivery, restarted the component process and controlled which status responses were presented to the reader. Both original receipts already existed at the owner.

| Status replies shown | Debit entries in the replies | Receipt matching A | Receipt matching B |
|---|---|---|---|
| None | No observation | None shown | None shown |
| B only | A and B | None shown | Original B |
| A and B | A and B | Original A | Original B |

**Inspect the middle row.** Take `value.operation` from [command A](run-1/A.json) and look it up in `reply.value.account.print_debits` in [the signed reply for B](run-1/B-only-status.json). The amount is 40. Now compare that operation ID with `reply.value.receipt.value.binding.operation` in the same reply. The receipt belongs to B. Green rejected that receipt for A with `other_original_operation` and accepted it for B. The same check works with [the second A](run-2/A.json) and [the second B reply](run-2/B-only-status.json). Both orders belong to the same training buyer. An implementation could expose an authorized, order-specific lookup without sharing an account summary.

The empty stage records withheld delivery. Green emitted no pending reply at that step. The reader observes two separate facts in a signed response. The account lists a debit under A's operation ID. Only the matching receipt binds the full set of expected fields for A in this check. The owner already held both originals. The exercise varied delivery to the observer, not their availability at the owner.

The verifier checks RSA signatures, derives expected bindings from the signed commands, and compares the nested receipts including signatures with the saved originals under the fixture's canonical JSON encoding. It checks the local observer's sequence, receipt IDs and hashes. The offline function `evidenceFor` uses just the expected binding and the replies shown at each stage. It separately checks the debit entry and the matching receipt. It also repeats the final comparison in reverse order offline. The original observer ran one final order. All three signed status replies report the same two debits and balance of 20 from an opening balance of 100.

See [input A](run-1/A.json), [input B](run-1/B.json), [original A](run-1/A-receipt.json), [original B](run-1/B-receipt.json), [B visible first](run-1/B-only-status.json), [read A](run-1/A-both-status.json), [read B](run-1/B-both-status.json) and [observer chronology](run-1/observer.jsonl).

## Scope

Green R8-RC3 en.1 for macOS arm64, BUILD.json SHA-256 `46bf2ded8f94d357b0b78dd5ac67d662addac3763bc7b437b70d1b95b608f78d`. Both series used fresh training identities. The issuer certificates and public keys establish consistency within each fixture. Owner snapshots and observer logs are local observations. The reader cannot independently attest wall-clock ordering, external identities or the completeness of the original databases.

These are Green records. The state names belong to the example. The two experiments use different training ledgers. The reader does not execute Green, run an AP2 processor, verify a mandate chain, certify AP2 compatibility, or demonstrate real settlement. No proposed storage architecture or protocol change is required to inspect the example.

This edition updates the explanation and the offline verifier. All 24 files inside the two run directories are unchanged. The Python sample reservation check discussed separately is outside this archive.
