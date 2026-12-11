# P4 · Can a reader tell whether the gate stopped a changed destination?

A buyer approved payee A. The order submitted to the gate named B. If the gate span goes missing, a reader can still spot the mismatch. Can the reader also tell whether the gate caught it?

We tested this question from [Joanne’s proposal in AAIF Observability #82](https://github.com/aaif/wg-observability-and-traceability/issues/82#issuecomment-7628750744) with Radiolaria’s execution kernel. The payee in a mock payment plays the same role as the destination queue in a ticket workflow. This is an independent experiment using synthetic OTLP/JSON.

## Try it with the saved exports

Run these commands from this directory with Python 3.12. The reader and verifier use only the standard library.

```sh
python3 -I -S -B reader.py < exports/changed-no-gate.otlp.json
python3 -I -S -B reader.py < exports/changed-no-submission.otlp.json
python3 -S -B verify.py
```

| Records available for the changed order | Independent comparison | Recorded gate decision | External effect |
| --- | --- | --- | --- |
| [All four spans](exports/changed.otlp.json) | Mismatch | FAIL_CLOSED, creditor mismatch | Unconfirmed |
| [Gate missing](exports/changed-no-gate.otlp.json) | Mismatch | Unknown | Unconfirmed |
| [Submission missing](exports/changed-no-submission.otlp.json) | Unknown | FAIL_CLOSED, creditor mismatch | Unconfirmed |

In the last row the reader can quote the gate’s reason. It lacks the submitted payee needed to check that reason independently.

## Two decisions, one observable input

Compare the two orders for payee A. The [first](exports/same.otlp.json) passed the gate. In the [second](exports/expired.otlp.json), the registry marked the same packet expired. The gate refused it. We used fixed IDs and logical times in separate replays and kept registry state local.

Removing only the gate span left the [first export](exports/same-no-gate.otlp.json) and [second export](exports/expired-no-gate.otlp.json) byte-for-byte identical. Each file is 3,388 bytes. Both have SHA-256 `d8f967f9e62f3def23e081289fe084cbc001d07edf5e707881832d6ea3149eda`.

```sh
cmp exports/same-no-gate.otlp.json exports/expired-no-gate.otlp.json
```

With those bytes and the same question, a reader cannot recover which decision the gate made. An export carrying independent registry evidence would provide additional information.

## What the kernel checked

We supplied a scripted approval for proposal P4 and an existing mock Action Commit Packet scoped to payee A and €1,250. P4 also labels the submitted child step in each isolated replay. The kernel checks the child step against the packet and local registry. The script supplies the approval record. This experiment does not authenticate a person.

| Single change from baseline | Step against packet | Full entry | Reported reason |
| --- | --- | --- | --- |
| None | PASS | PASS | None |
| Submitted `creditor_ref` only | FAIL_CLOSED | FAIL_CLOSED | `child_creditor_mismatch` |
| Packet ID added to `expired_packet_ids` only | PASS | FAIL_CLOSED | `packet_registry_expired_packet` |

The expiry control changes a registry entry directly. The packet TTL stays at 3,600 seconds. Both refusals require a return to Root. A pass admits the step to the mock corridor. The [kernel reports](exports/kernel-results.json) show zero payments and zero receipts. From the nine exports alone, enforcement remains unknown and the effect unconfirmed. None of them carries an execution span or a service receipt.

[Packet and step](https://github.com/AAkhtanin/hedgehog-os/blob/0012aa19568e852d68498813a90a1f8854e09fb2/hedgehog/action_commit_packet_v02.py#L655-L686) · [Registry](https://github.com/AAkhtanin/hedgehog-os/blob/0012aa19568e852d68498813a90a1f8854e09fb2/hedgehog/action_commit_packet_v02.py#L1132-L1133) · [Full entry](https://github.com/AAkhtanin/hedgehog-os/blob/0012aa19568e852d68498813a90a1f8854e09fb2/hedgehog/action_commit_packet_v02.py#L1197-L1256) · [Existing kernel test](https://github.com/AAkhtanin/hedgehog-os/blob/0012aa19568e852d68498813a90a1f8854e09fb2/tests/test_action_commit_packet_contract_corridor_v02.py#L275-L290)

## A separate question about proposal identity

In the [SQLite workflow](https://github.com/aaif/wg-observability-and-traceability/issues/82#issuecomment-7571852572), P2 updates a ticket and [P3 creates another ticket](https://github.com/aaif/wg-observability-and-traceability/issues/82#issuecomment-7605993989). We used P4 for a fresh proposal. Under [draft R4](https://github.com/aaif/wg-observability-and-traceability/blob/e82abf1e58b066c586c25767edfba862c4ebd027/working-documents/AGENT-BEHAVIOR-TRACE-MODEL-CONTRACT.md#L58), an approval references one proposal.

The two remaining files show approval of P1 and a fresh P4 with the [same destination](exports/new-id-same.otlp.json) or a [different destination](exports/new-id-changed.otlp.json). In both files P1 has a recorded approval. P4’s approval is unknown. These two reader controls contain no gate call.

```sh
python3 -I -S -B reader.py P1 < exports/new-id-same.otlp.json
python3 -I -S -B reader.py P4 < exports/new-id-same.otlp.json
```

## Rebuild the exports

The saved exports come from [build.py](build.py). It projects the kernel’s actual admission reports into synthetic spans. The names beginning with `fixture.` are local to this example. Run each file separately because the IDs are reused deliberately. The commands below assume a POSIX shell and Python 3.12. Use a fresh output directory.

```sh
git clone --no-checkout https://github.com/AAkhtanin/hedgehog-os.git kernel
git -C kernel checkout --detach 0012aa19568e852d68498813a90a1f8854e09fb2
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install 'jsonschema==4.26.0' 'cryptography==48.0.0'
python3 -B build.py kernel rebuilt
python3 -S -B verify.py rebuilt
diff -r exports rebuilt
```

Recorded with Python 3.12.16, jsonschema 4.26.0 and the [kernel’s pinned cryptography 48.0.0](https://github.com/AAkhtanin/hedgehog-os/blob/0012aa19568e852d68498813a90a1f8854e09fb2/pyproject.toml). The generator checks the SHA-256 of the kernel module. Rebuilding should reproduce all nine exports and the separate kernel report.

## How to challenge the result

[reader.py](reader.py) receives one export on standard input and a question scoped by action and tenant. It uses neither the registry nor case names. It assumes at most one span per driver role for each action. [verify.py](verify.py) holds the expected answers, checks the removed spans and starts a fresh reader process for each file. It also checks all 108 within-file span orders. Extra in-memory controls exercise receipt deduplication and action, tenant and service matching. They do not verify signatures.

A changed payee that passes, a registry-expired packet admitted by the full gate, or different bytes in the two A files after removal would falsify the corresponding result. A reader claiming to have observed refusal in the missing-gate file or to have compared payees in the missing-submission file overstates the evidence.

A separate [Radik purchase trace](https://github.com/AAkhtanin/radiolaria-site/blob/b9585899103d6f538b0f60e80cadfc33493ef861/public/assets/milestones/green-21-3-live-questions/purchase-original.otlp.json) shows why the exported fields matter. The bank’s posting and reconciliation spans share a signed-document hash. The `payment.confirm` span alone does not identify an approved payee. P4 is a separate synthetic test.

[Recorded verifier output](checks.txt) · [File checksums](SHA256SUMS) · [AAIF discussion](https://github.com/aaif/wg-observability-and-traceability/issues/82)

ChatGPT assisted with the experiment design, code, execution and writing. Gemini reviewed the draft.
