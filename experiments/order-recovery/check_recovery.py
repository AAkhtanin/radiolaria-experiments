#!/usr/bin/env python3
"""Compare two recovery questions offline. Python 3.10+, no third-party packages.

KARS inputs model fields in the controller's outgoing status patches. They
are source-derived fixtures, not observations of objects in a live cluster.
Pass a local Azure/kars checkout as an optional argument to check those
fields against the pinned source. The order input is an archived Mac report.
"""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

REV = "200efe5b7b62399c7ce085b782f29659ae25c469"
PINS = {
    "controller/src/kars_sre_action_reconciler.rs": "5b755b66f5783abf39f13ac710611964617ea328c3091e6869c0b5224cfbed27",
    "controller/src/kars_sre_action.rs": "6d329c67a3ec3c95da2a10d59bad65f95746b3cb631035bc499641a7967aa563",
    "docs/api/crd-reference.md": "a080957bf401232d7adb31961ad93df262f29784606b7e86698f28cb3ea1b884",
}
REPORT = "356aad443c6acab7fad27e105894ce3d71c727eb963c2445f88301a628742dc8"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_pinned(path, pin):
    b = path.read_bytes()
    require(sha256(b).hexdigest() == pin, f"Unexpected file revision: {path.name}")
    return b.decode("utf-8")


def check_source(root):
    """Check specific code shapes in this revision, not general Rust semantics."""
    rust, types, docs = [read_pinned(root / k, pin) for k, pin in PINS.items()]
    y = docs.split("phase: Applied ", 1)[1].split(chr(96)*3, 1)[0]
    for label in ("Available", "Recovered"):
        require(re.search(r"type: " + label + r"[^\n]*\n\s*status: \"True\"", y), "API example changed")
    require("True iff post-apply observation passed" in types, "Type docs changed")
    applied = rust.split('"phase": PHASE_APPLIED,', 1)[1].split(".await?", 1)[0]
    stamp = rust.split("async fn stamp_phase(", 1)[1].split("async fn patch_status(", 1)[0]
    require('cond(COND_TYPE_AVAILABLE, "False", REASON_PENDING_RECOVERY' in applied, "Applied availability changed")
    require('cond(COND_TYPE_EXECUTED, "True"' in applied, "Applied execution changed")
    require(re.findall(r"cond\(\s*COND_TYPE_(\w+)", stamp) == ["AVAILABLE", "APPROVED", "DEGRADED"], "Condition list changed")
    require(re.search(r"COND_TYPE_AVAILABLE,\s*bool_status\(phase == PHASE_RECOVERED\)", stamp), "Recovered availability changed")
    require('"phase": phase,' in stamp and '"conditions": conds' in stamp, "Patch changed")
    require(len(re.findall(r"stamp_phase\(\s*&api,\s*&name,\s*PHASE_RECOVERED,", rust)) == 2, "Recovery paths changed")
    print("Matched three pinned files and both recovered paths in Azure/kars", REV)


def verdict(game, returned):
    values = []
    for role in ("bank", "kitchen"):
        row = game[role]
        values.append((row.get("original_sha256"), returned.get(role), row.get("consumer_sha256")))
    if any(not isinstance(h, str) or not re.fullmatch("[0-9a-f]{64}", h) for triple in values for h in triple):
        return "incomplete"
    return "match" if all(a == b == c for a, b, c in values) else "conflict"


def main():
    if len(sys.argv) > 2:
        raise SystemExit("Usage: python3 -I -S -B check_recovery.py [local-kars-checkout]")
    if len(sys.argv) == 2:
        check_source(Path(sys.argv[1]))
    # Only keys relevant to a reader of the two outgoing patches.
    for phase, patch in [("Applied", {"Available":"False", "Executed":"True"}),
                         ("Recovered", {"Available":"True"})]:
        print(f"Patch fixture   phase={phase:9} Available={patch['Available']:5} Recovered condition={patch.get('Recovered', 'absent')}")
    report = Path(__file__).resolve().parent / "Checks" / "automatic-verified.json"
    games = json.loads(read_pinned(report, REPORT))["games"]
    require(len(games) == 2 and games[0]["order_id"] != games[1]["order_id"], "Need two distinct orders")
    require(games[0]["output"] == games[1]["output"], "Different baskets")
    totals = [(g["output"]["amount_minor"], g["bank"]["executor_starts"], g["kitchen"]["executor_starts"]) for g in games]
    require(totals == [(2400, 1, 1)] * 2, "Counts or price changed")
    print("Hold the Recovered patch constant. Vary only the order evidence.")
    for i, game in enumerate(games):
        other = games[1-i]
        actual = {k:game[k]["recovered_sha256"] for k in ("bank","kitchen")}
        wrong = dict(actual, bank=other["bank"]["recovered_sha256"])
        missing = {"bank":actual["bank"]}
        outcomes = [verdict(game, x) for x in (actual, wrong, missing)]
        require(outcomes == ["match", "conflict", "incomplete"], "Unexpected pairing")
        print("Order", "AB"[i], "    original:", outcomes[0], "   swapped bank:", outcomes[1], "   missing kitchen:", outcomes[2])
    print("No cluster, writes or retries. This compares recorded digest links only.")


if __name__ == "__main__":
    main()
