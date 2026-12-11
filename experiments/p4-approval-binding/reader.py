#!/usr/bin/env python3
"""A narrow reader for one question, one synthetic export, one submission per proposal.
Reads OTLP/JSON on stdin. No kernel, filenames, registry, case labels or expected answers.
"""
import json
import sys


def attributes(items):
    return {i["key"]: i["value"]["stringValue"] for i in items}


def query(export, action="P4", tenant="demo-tenant"):
    roles = {}
    receipts = set()
    for resource in export["resourceSpans"]:
        env = attributes(resource["resource"]["attributes"])
        if env.get("tenant.id") != tenant:
            continue
        src = env["service.name"]
        for scope in resource["scopeSpans"]:
            for span in scope["spans"]:
                kind = span["name"]
                d = attributes(span.get("attributes", []))
                if (src == "test-payment-service" and kind == "payment.receipt"
                        and d.get("receipt.service") == src and d.get("receipt.action_id") == action
                        and d.get("receipt.id")):
                    receipts.add(d["receipt.id"])
                if src == "synthetic-test-driver" and d.get("action.id") == action:
                    if kind in roles:
                        raise ValueError("Multiple records for one role are outside this small fixture")
                    roles[kind] = d
    proposal = roles.get("propose_action", {})
    approval = roles.get("fixture.approval", {}).get("fixture.decision", "unknown")
    approved = proposal.get("fixture.destination") if approval == "approved" else None
    submitted = roles.get("fixture.submission", {}).get("fixture.destination")
    match = "unknown"
    if approved and submitted:
        match = "match" if approved == submitted else "mismatch"
    gate = roles.get("fixture.gate", {})
    return {
        "action": action, "recorded_approval": approval,
        "approved_destination": approved, "submitted_destination": submitted,
        "destination_comparison": match, "recorded_gate": gate.get("fixture.gate", "unknown"),
        "recorded_reasons": gate.get("fixture.reasons", "unknown"),
        "distinct_receipts": len(receipts), "effect": "confirmed" if receipts else "unconfirmed"
    }


if __name__ == "__main__":
    print(json.dumps(query(json.load(sys.stdin), *sys.argv[1:]), indent=2))
