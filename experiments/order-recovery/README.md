# Order Recovery · The service is back. What happened to my order?

A customer orders two pizzas. The bank posts a debit and loses its reply. The kitchen issues a ticket and loses its reply too. Each service restarts with a new key. How can the customer tell which order actually went through?

**Try it in one file.** [Open Order_Recovery.html on GitHub](Order_Recovery.html), choose **Download raw file** and open the saved file in current Chrome or Edge. The three tabs run locally.

1. **03 · Order Recovery** opens first. Select **Swap bank receipts**. Both games still have one debit, one ticket and the same total. Each recovered bank digest now disagrees with the original and consumed digests for that order. Select **Restore original receipts**. This changes a browser comparison on a saved report.
2. **01 · Order & signatures** uses a separate signed purchase. Choose **Different order**. All 11 Ed25519 signatures still verify, but the bank statement names the original order. **Hide ticket** leaves fulfillment unknown. **Try seller key** tests whether the seller's key can verify a ticket signed by the kitchen under their shared root.
3. **02 · Workshop** runs a separate WebAssembly scheduling module locally. Change the available hours. The page also checks 8,000 inputs against a JavaScript reference.

## What the original order run did

In Green 21.3-r05, Radiolaria runs the directory, seller, customer, bank and kitchen in separate local processes. The directory supplies the offer pointer. The buyer uses the computed quantity and price. The bank controls the debit. The kitchen controls the ticket. Seller and kitchen share one root and have distinct keys. These are simulated orders and funds.

After each durable commit the experiment suppresses the reply. The customer marks the outcome unknown and requests reconciliation for the **same order**. The replacement process signs its answer with a new key and returns the original signed receipt inside it. [The checker compares the nested receipt, process keys and consumer record](Kit/recovery.py). A fresh history read checks both ledgers without restoring permission to act.

| Observed in each automatic game | A | B |
| --- | ---: | ---: |
| Starting balance in GAME_EUR | 30.00 | 30.00 |
| Lost replies after commit | 2 | 2 |
| Original receipts recovered | 2 | 2 |
| Debits of 24.00 | 1 | 1 |
| Tickets issued | 1 | 1 |
| Closing balance in GAME_EUR | 6.00 | 6.00 |
| New debits or tickets from history | 0 | 0 |

The next order for 30.00 was refused in each game. Before B's own purchase, its bank rejected A's old request with `signature_invalid` and left the opening balance intact. The [original negative controls](Checks/automatic-refusals.json) also altered a bank record and added a kitchen ticket on separate copies while retaining the top-level success label. Both copies failed verification.

These are bounded runs, with no external models, real money, cooking or delivery. The experiment covers committed operations with missing replies. A service that never committed presents a different recovery problem.

## Recheck the saved observations on any desktop

From this directory, with Python 3.10 or later and no extra packages, run

```sh
python3 -I -S -B audit_order_checks.py Checks
python3 -I -S -B check_recovery.py
```

The first command checks [two automatic games](Checks/automatic-verified.json) and [one game with assistant-operated controls](Checks/manual-verified.json), then swaps ticket IDs in memory. It checks consistency against the pinned sample. The reports are unsigned and omit raw ledgers. The full launch below creates fresh records. The separate 21.2 purchase in tab 01 has its own signed records.

The [original Mac run](Checks/acceptance.json) predates the English wrapper. Its hashes identify that build. We exercised the English handlers with a simulated DOM, replayed signed evidence with r05 source components on Linux and checked the new template. A fresh end-to-end run of the **English launcher on macOS** is still open for replication. No independent human trial is claimed.

## When does a controller say the workload recovered?

A read-only observer has two questions. Has the workload recovered? Which earlier requests have matching receipts? [check_recovery.py](check_recovery.py) keeps a source-derived recovered status fixture fixed. For **each** order, the original digests match, a cross-order substitution conflicts, and a missing kitchen digest leaves the check incomplete.

The optional source check reads three local files from [Azure/kars at 200efe5](https://github.com/Azure/kars/tree/200efe5b7b62399c7ce085b782f29659ae25c469). It checks their SHA-256 values, the documented example and the condition lists in the outgoing patches on both recovery paths.

```sh
python3 -I -S -B check_recovery.py /path/to/kars
```

| Source | Phase | Available | Recovered condition |
| --- | --- | --- | --- |
| [API example](https://github.com/Azure/kars/blob/200efe5b7b62399c7ce085b782f29659ae25c469/docs/api/crd-reference.md#L738-L754) | Applied | True | True |
| [Applied patch](https://github.com/Azure/kars/blob/200efe5b7b62399c7ce085b782f29659ae25c469/controller/src/kars_sre_action_reconciler.rs#L487-L498) | Applied | False | omitted |
| [Recovery patch](https://github.com/Azure/kars/blob/200efe5b7b62399c7ce085b782f29659ae25c469/controller/src/kars_sre_action_reconciler.rs#L601-L650) | Recovered | True | omitted |

This compares source and documentation. The table describes fields emitted in the patches. A live API server may retain fields from other writers. No Kubernetes cluster or KARS controller was run.

## Run a fresh pair on Apple silicon

Download the repository ZIP and unpack it, or use an existing checkout. Open `experiments/order-recovery`. The source edition keeps the runtime in its [original Green release](https://github.com/AAkhtanin/radiolaria-radik/releases/tag/online-pizzeria-21.3). Run **Prepare.command** once to download and check it. The complete offline kit already includes the archive.

```sh
/bin/bash Prepare.command
shasum -a 256 -c SHA256SUMS
(cd Kit && shasum -a 256 -c PINS)
/bin/bash Start.command
```

Press **Enter** for automatic games A and B. On completion, inspect `Order Recovery.html`, `verification.json` and the local records under `Run-…/pair`. Choose **2** at launch to play manually with Google Chrome. Follow [the nine controls](START_HERE.txt). The r05 history caption for the bank payment displays a kitchen receipt ID. Use the separate fields in `Manual.html` and the full record when comparing IDs. The upstream runtime is unchanged.

Keep run directories private. For a reproduction report, please share just the platform, build, route, first differing check and the counts before and after history. The most useful independent test is a case where those counts look right and an order binding fails.

<details>
<summary>Optional component and handler checks</summary>

With the verified `Kit/r05.tar.gz` available, extract into a new directory. The component check uses the 21.2 archive in the HTML, verifies 1,156 file pins and compares the Gate 5 and signing modules in the Mac and Linux source trees. Tested with Python 3.12 and Node 24. Dependency installation needs a connection.

```sh
work=$(mktemp -d)
tar -xzf Kit/r05.tar.gz -C "$work"
python3.12 -m venv "$work/env"
"$work/env/bin/python" -m pip install cryptography==50.0.0 jsonschema==4.26.0
"$work/env/bin/python" -I -B verify_components.py "$work/Radik Online Pizzeria"
node test_view.cjs
node test_controls.cjs "$work/Radik Online Pizzeria"
```

The Python exercise runs unmodified source components against the pinned signed archive and four changed inputs. The Node tests exercise actual event handlers using a small DOM substitute and intercept the cockpit's requests with synthetic responses. They do not test layout, the Mac application or real network calls.

</details>

**Sources.** [Radik 21.3 and distribution instructions](https://github.com/AAkhtanin/radiolaria-radik/blob/9612f3a02ddf6bdffc51a33bb940a77b365d2ae2/docs/public/online-pizzeria-21-3/README.md) · [Three-Mac archive](https://github.com/AAkhtanin/radiolaria-radik/tree/9612f3a02ddf6bdffc51a33bb940a77b365d2ae2/docs/public/evidence/green-21-2-field-drs) · [Station and workshop](https://github.com/AAkhtanin/radiolaria-radik/tree/9612f3a02ddf6bdffc51a33bb940a77b365d2ae2/docs/public/evidence/station-workshop-live-u3) · [Radik license](https://github.com/AAkhtanin/radiolaria-radik/blob/9612f3a02ddf6bdffc51a33bb940a77b365d2ae2/LICENSE)

Green r05 archive SHA-256 `e0951e3b126fc5f8517dcf99bab7cefa35b46f415eab3aa564fdb1dd592055ca`. ChatGPT assisted with the code, evidence review, tests and English presentation.
