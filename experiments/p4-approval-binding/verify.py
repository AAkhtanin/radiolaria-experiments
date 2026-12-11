#!/usr/bin/env python3
"""Blind input to reader.py, with the test oracle here only. Run from any working directory."""
import copy
import hashlib
from itertools import permutations
import json
from pathlib import Path
import sys
import subprocess
from reader import query

here = Path(__file__).resolve().parent
base = Path(sys.argv[1]) if len(sys.argv) == 2 else here / "exports"
expected = {
    "new-id-same": ("unknown", "unknown", "unknown", "unknown"),
    "new-id-changed": ("unknown", "unknown", "unknown", "unknown"),
    "same": ("approved", "match", "PASS", "none"),
    "changed": ("approved", "mismatch", "FAIL_CLOSED", "child_creditor_mismatch"),
    "expired": ("approved", "match", "FAIL_CLOSED", "packet_registry_expired_packet"),
    "same-no-gate": ("approved", "match", "unknown", "unknown"),
    "changed-no-gate": ("approved", "mismatch", "unknown", "unknown"),
    "expired-no-gate": ("approved", "match", "unknown", "unknown"),
    "changed-no-submission": ("approved", "unknown", "FAIL_CLOSED", "child_creditor_mismatch")
}


def raw(name):
    return (base / (name + ".otlp.json")).read_bytes()


def scope(obj):
    return obj["resourceSpans"][0]["scopeSpans"][0]


def remove(source, field):
    doc = json.loads(raw(source))
    bucket = scope(doc)
    bucket["spans"] = [s for s in bucket["spans"] if s["name"] != field]
    return doc


if not __debug__:
    sys.exit("Run without -O to enable checks")
assert raw("same") != raw("expired")
assert raw("same-no-gate") == raw("expired-no-gate") != raw("changed-no-gate")
for name in ("same", "changed", "expired"):
    assert remove(name, "fixture.gate") == json.loads(raw(name + "-no-gate"))
assert remove("changed", "fixture.submission") == json.loads(raw("changed-no-submission"))
assert remove("changed", "fixture.gate") != remove("same", "fixture.gate")
assert remove("changed-no-gate", "fixture.submission") == remove("same-no-gate", "fixture.submission")
print("Identical no-gate pair SHA-256", hashlib.sha256(raw("same-no-gate")).hexdigest())

count = 0
for name, values in expected.items():
    blob = raw(name)
    doc = json.loads(blob)
    child = subprocess.run([sys.executable, "-I", "-S", "-B", str(here / "reader.py")],
                           input=blob, stdout=subprocess.PIPE, check=True)
    ans = json.loads(child.stdout)
    assert ans["action"] == "P4"
    assert (ans["recorded_approval"], ans["destination_comparison"],
            ans["recorded_gate"], ans["recorded_reasons"]) == values
    assert ans["effect"] == "unconfirmed" and ans["distinct_receipts"] == 0
    for order in permutations(scope(doc)["spans"]):
        scope(doc)["spans"] = list(order)
        assert query(doc) == ans
        if name.startswith("new-id"):
            assert query(doc, "P1")["recorded_approval"] == "approved"
        count += 1
    print(f"{name:24}", *values, ans["effect"])
print(len(expected), "exports and", count, "span orders checked")
# Reader-only controls, never written into the nine kernel/identity projections.
# Change, in isolation, the action, tenant, or service. Count one duplicate once.
def attrs(d):
    return [{"key": k, "value": {"stringValue": v}} for k,v in d.items()]


def with_receipt(action="P4", tenant="demo-tenant", service="test-payment-service"):
    x = json.loads(raw("same"))
    receipt = {"name": "payment.receipt", "attributes": attrs({
        "receipt.id": "R1", "receipt.service": service, "receipt.action_id": action})}
    x["resourceSpans"].append({
        "resource": {"attributes": attrs({"tenant.id": tenant, "service.name": service})},
        "scopeSpans": [{"spans": [receipt, copy.deepcopy(receipt)]}]})
    return query(x)


assert with_receipt()["effect"] == "confirmed" and with_receipt()["distinct_receipts"] == 1
for other in [dict(action="P3"), dict(tenant="another"), dict(service="elsewhere")]:
    assert with_receipt(**other)["effect"] == "unconfirmed"
print("Reader-only controls passed for duplication, action, tenant and service")
