# A replacement Pod answered. Did the customer have a ticket?

**Order Recovery II · Radiolaria Green + Azure KARS on Kubernetes**

At 10:22:07.280 UTC the replacement handler answered a probe. One millisecond later the same buyer was still waiting for a kitchen receipt. The kitchen had already issued the ticket. What could the buyer safely do next?

**[Download the single-file viewer](https://raw.githubusercontent.com/AAkhtanin/radiolaria-experiments/main/experiments/order-recovery-kars/RADIK_KARS_OFFLINE.html)** and open the saved HTML in current Chrome or Edge. Choose **Verify evidence**, then compare **Other receipt** with **Green records**. If the browser shows source, use **Download raw file** on the [GitHub file page](RADIK_KARS_OFFLINE.html). The viewer checks the embedded recording locally. [Read the seven source records as text](RADIK_KARS_REVIEW.txt) or [inspect the code](lab/kit/).

## What happened on 12 December 2026

The buyer found the offer through the directory and ordered two pizzas for 24 GAME EUR. The bank and the kitchen each committed once and lost their replies. The buyer recovered the bank receipt first. With the kitchen outcome still unknown, Green kept the order and payment reference and allowed a lookup. The lookup service was down.

| UTC | Observation | What the buyer could establish |
| --- | --- | --- |
| 10:22:04.440 | The kitchen had recorded a ticket. Its reply was withheld. | Payment confirmed, ticket unknown. |
| 10:22:05.650 | The API audit records the KARS controller deleting the blocking quota. | The cluster can create a Pod. The order is still open. |
| 10:22:07.280 | The new Pod answered a fresh probe. | At 07.281 the buyer still had zero kitchen receipts. |
| 10:22:07.311 | The handler returned a lookup command bound to the queued job. | The buyer still needed the kitchen's evidence. |
| 10:22:07.425 | A separate reader checked a genuine receipt from another 24 GAME EUR purchase on a copy. | The other receipt did not establish this order. |
| 10:22:08.885 | The buyer accepted the original signed receipt inside a newly signed response. | The ticket was confirmed. |
| 10:22:35.744 | The observer sampled the KARS action in phase `Recovered`. | The buyer had already finished reconciliation. |

[Service and API observations](lab/evidence/service.json) · [Green events, keys and receipts](lab/evidence/green.json) · [Clock alignment and reading guide](RADIK_KARS_REVIEW.txt)

The lab driver requested one replica while a zero-Pod quota prevented creation. After scripted approval, **KARS v0.1.28** ran `DeleteResourceQuota`. The [API extract](lab/evidence/service.json) identifies the controller service account and HTTP 200. Kubernetes then created the replacement Pod. A [separate direct ScaleDeployment probe](lab/kit/scale-failure.json) returned HTTP 400. [Setup, versions and limitations](lab/NOTES.md) describe both paths.

A read-only client can compare the [documented example](https://github.com/Azure/kars/blob/200efe5b7b62399c7ce085b782f29659ae25c469/docs/api/crd-reference.md#L738-L754) with `action.observations`. We sampled `Applied` with `Available=False`, then `Recovered` with `Available=True`. Neither snapshot contained a condition of type `Recovered`. The latter used that word as a reason. The application probe and the controller's observation answer different questions.

## Who can finish the order?

[Green 21.3-r05](https://github.com/AAkhtanin/radiolaria-radik/releases/tag/online-pizzeria-21.3) ran the directory, buyer, seller, training bank and kitchen as local processes on an Apple silicon Mac. The seller and kitchen shared a root with distinct keys. The bank controlled the debit and the kitchen controlled ticket issuance. A local single-node kind cluster (Linux arm64, Kubernetes v1.35.0) ran KARS and a Python HTTP handler.

The handler had no owner keys or access to the ledgers. The [bridge](lab/kit/bridge.py#L69-L93) checked the run, order, bank receipt digest, nonce and Pod UID before the owner could admit a reconciliation command. Green restarted the kitchen under a new key. The buyer could verify the new answer and the original receipt inside it under different keys. The receipt's SHA-256 matched at commit, return, acceptance and history read.

| Evidence presented for the open order | Result |
| --- | --- |
| No receipt, tested on a copy | `MISSING_RECEIPT` · unresolved |
| Valid signatures, same total, different order and payment, tested on a copy | `WRONG_ORDER` · unresolved |
| Original receipt returned by the replacement kitchen | Accepted by the running buyer |

[Order and payment checks](lab/kit/proof.mjs#L40-L65) · [Buyer and history checks](lab/kit/verify.mjs#L117-L146)

One training debit, one kitchen ticket, balance 30 → 6 GAME EUR. A new draft for 30 was refused. Reading history produced zero new debits or tickets.

## Can the right receipt still be attached to the wrong call?

A follow-up [executable check](swap-attempts.mjs) exchanges **whole signed replies** on two copies of this recording. At the bank it exchanges the reconciliation reply with a duplicate POST reply. At the kitchen it does the same with a duplicate ACCEPT reply. The original effect preceded both replies in each pair.

All four outer signatures verify. Both replies in each pair carry the same original receipt for the same order. Yet **zero of four** signed `request_ref` values match their new request slots. The [unchanged verifier](lab/kit/verify.mjs#L124-L139) rejects each swapped copy and accepts the original again. [Saved results](swap-results.json)

This control holds the recorded request IDs fixed. The signed reconciliation request is retained. For the duplicate we rely on the recorded ID, without its full request body. These records alone cannot independently authenticate the entire population of attempts.

## Run it yourself

**Offline with Node.js 22 or later.** In a checkout, from this directory, run the two checks below. No packages, Docker or cluster are needed.

```sh
(cd lab && node kit/check.mjs evidence)
node swap-attempts.mjs
```

Expect `VERIFIED` and five rejected modifications in the first check. The second reports two refused copies, four mismatches and a successful recheck. The additional swap test lives alongside the original kit. The [offline viewer](RADIK_KARS_OFFLINE.html) checks 20 distinct Ed25519 signatures and the original five controls.

**Fresh local game.** Download the [original ZIP](RADIK_Order_Recovery_KARS_20261212.zip), check its SHA-256, unpack it to a writable folder and follow the [Mac instructions](lab/README.md). A fresh run needs native macOS arm64, Docker Desktop, kubectl, Python 3.11+, Node.js 22+, sandbox-exec and pinned downloads. Run `/bin/bash Run.command` from the extracted Order Recovery directory. Keep private work directories local.

```text
99a82c3c66f41b658c4c718c5fad43b9fe96be364e5e83881a64cf1383be7514
```

[Checksums](SHA256SUMS) · [Controller and image pins](lab/NOTES.md) · [Microsoft license](lab/kit/KARS-LICENSE) · [Earlier experiment](../order-recovery/README.md)

## Try a failure from your own system

Pick a request whose reply can disappear after commit. Before running it, name the party that owns the effect, the evidence it can return and the condition that must keep the request open. For example, a seat reservation might expire before the replacement handler answers. Would a valid old confirmation still justify promising that seat?

Use the [handler](lab/kit/handler.py) and [bridge](lab/kit/bridge.py) as the integration points. Replace the domain adapter and its acceptance checks for a different service. The supplied launcher implements the order scenario only. A second effect, a mismatched receipt closing the order, or a new permission created by a history read would falsify the corresponding claim. Please report the first disagreement, including the input and which check failed.

**Scope.** One recorded local training purchase, one operator scripting distinct approval roles, no inference calls and no real funds. The public key anchors and selected audit records come from that lab. A fresh independent run remains open. AI tools assisted with implementation, checks and writing.
