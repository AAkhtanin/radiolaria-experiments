# Order Recovery · Green and Azure KARS

Open **Order Recovery.html** in Chrome. No connection or installation is needed for the saved view. The second column is selected. Read across the two tracks, then select **Other receipt** and **Original receipt**. Expand the evidence rows for identities, signatures and message counts. All record links are local.

## Repeat the experiment

Use an unpacked, writable folder on a native Apple silicon Mac. Start Docker Desktop with Linux containers. Have the Docker CLI, kubectl, Python 3.11+ and Node.js 22+ installed. Use a current macOS with sandbox-exec and a folder shared with Docker Desktop. Allow about 3 GB of free space for uncached tools and images. Check the ZIP hash supplied separately before executing code.

From this folder in Terminal run

    /bin/bash Run.command

This creates one new game and a disposable single-node kind cluster. It uses only a local Docker socket, a new Docker configuration and a new kubeconfig. Official, pinned public downloads may be required. It checks for a local r05 archive in the Radik folder under Downloads first. It can also extract r05 from the pinned older Order Recovery ZIP there. No account, model provider, hosted directory or cloud cluster is used. The game runs with outbound networking denied. Both the proposer and approving operator are scripted training identities. The scripted test owner confirms the drafts and conditional reconciliation through the normal Green controls.

Open **Order Recovery.html** inside the new **Run-orlab-…** folder. It is labelled **Fresh run · saved locally**. The page at the top of this kit always shows the recorded run. Keep the folder structure intact.

To check the recorded and fresh results offline, including independent rejection tests, run

    /bin/bash Verify.command

Node.js and the Mac checksum utility suffice. To check just the supplied recording, add `evidence` to that command. A verification error exits nonzero. The fresh command never retries a game. If it stops, retain the printed private directory and review the first failure locally. Do not share the directory. It may contain game databases, transient credentials and personal paths.

The new cluster is removed automatically. For an interrupted run, close the foreground run first, then use

    /bin/bash Cleanup.command

Cleanup is restricted to this copy's disposable cluster identities. It preserves evidence, private work directories, local Docker image caches and unrelated resources. After successful cleanup, the owner can discard the hidden `.private` folder in this copy. Keep the run folders for replay.

## What happened

1. Green uses its own directory and native Work to price two Margheritas. The training bank commits one debit and withholds the reply. Its replacement returns the original receipt. The kitchen commits one ticket and withholds its reply. The buyer sees an unknown delivery outcome.
2. The old handler is gone. The Mac holds a lookup job. A call at zero replicas fails. The driver requests one replica under a zero-Pod quota. The ReplicaSet reports a refused creation. No handler is available at approval time.
3. A deterministic proposer creates a Pending KarsSREAction. A second scripted identity tests its UID and exact spec, then approves it. The upstream KARS controller deletes only the lab quota. Kubernetes creates the replacement Pod. A new nonce round trip succeeds while the same buyer process still has zero kitchen receipts. The controller's Recovered condition can come later.
4. Only that Pod receives the queued lookup. It has no owner key or mounted service account token. A changed command fails the bridge's binding check. The receipt comparison runs on copies while the original buyer waits. Missing evidence leaves the outcome open. A second purchase has two valid signatures and the same price, but a different order and bank receipt. This test does not inject a counterfeit message into Green.
5. For the matching command, Green's supervisor starts the second kitchen process. The customer consumes the recovered ticket with the original signature inside a new signed reply. A separate draft for 30 GAME EUR is refused. A fresh history reader checks unchanged ledgers and no restored authority.

The separate ScaleDeployment probe failed on the pinned upstream version. See [the engineering notes](NOTES.md) for the exact cause, evidence scope and pins. The fresh command exercises the verified quota route.
