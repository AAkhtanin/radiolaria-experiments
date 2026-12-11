#!/usr/bin/env python3
"""Build the projections from an unmodified local checkout. No network or execution adapter."""
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import json
import sys

if not __debug__:
    sys.exit("Run without -O to enable checks")
if len(sys.argv) != 3:
    raise SystemExit("Usage: python3 -B build.py /path/to/hedgehog-os NEW_OUTPUT_DIRECTORY")
checkout = Path(sys.argv[1]).resolve()
output = Path(sys.argv[2]).resolve()
module = checkout / "hedgehog/action_commit_packet_v02.py"
digest = sha256(module.read_bytes()).hexdigest()
if digest != "e24b8c4bd3284c4b9db8944e2a9c268d26816956880ffb0700700bbf3fdc59ac":
    raise SystemExit("Unexpected kernel module. Use 0012aa19568e852d68498813a90a1f8854e09fb2")
sys.path.insert(0, str(checkout))
from hedgehog import action_commit_packet_v02 as acp

p, c, step, reg = acp.build_supplier_a_packet_corridor_validation_fixture_v02()
a = p.scope.creditor_ref
expired = replace(reg, expired_packet_ids=(p.packet_id,))
assert Path(acp.__file__).resolve() == module
assert p.scope.amount == step.amount == "1250.00" and p.scope.currency == "EUR"
assert p.ttl.ttl_seconds == step.ttl_seconds == 3600 and a == step.creditor_ref
assert not p.real_world_effects_allowed and not reg.expired_packet_ids
output.mkdir(parents=True, exist_ok=False)


def attributes(fields):
    return [{"key": k, "value": {"stringValue": str(v)}} for k, v in fields.items()]


def span(index, name, action, **fields):
    # Identical logical times and IDs in every isolated replay. Never merge exports.
    start = 1783468800000000000 + index * 1000000
    return {"traceId": "eab559d451db4ad8bc2c333344445555", "spanId": f"{index:016x}",
            "name": name, "kind": 1, "startTimeUnixNano": str(start),
            "endTimeUnixNano": str(start + 100),
            "attributes": attributes({"action.id": action, **fields})}


def export(tag, records):
    data = {"resourceSpans": [
        {"resource": {"attributes": attributes({"service.name": "synthetic-test-driver",
                                                 "tenant.id": "demo-tenant"})},
         "scopeSpans": [{"scope": {"name": "local-p4-fixture"}, "spans": records}]}
    ]}
    (output / (tag + ".otlp.json")).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")


def proposal(n, action, dest):
    return span(n, "propose_action", action,
                **{"fixture.destination": dest, "fixture.amount": p.scope.amount,
                   "fixture.currency": p.scope.currency})


def approve(n, action):
    return span(n, "fixture.approval", action, **{"fixture.decision": "approved"})


# Identity-only controls. No kernel or downstream gate involved in these two mock exports.
for tag, dest in [("new-id-same", a), ("new-id-changed", "other")]:
    export(tag, [proposal(1, "P1", a), approve(2, "P1"), proposal(3, "P4", dest)])

summary = []
for tag, dest, registry, reason in [
    ("same", a, reg, ()),
    ("changed", "other", reg, ("child_creditor_mismatch",)),
    ("expired", a, expired, ("packet_registry_expired_packet",))
]:
    # P4's proposal and recorded approval are controlled fixture inputs.
    # The kernel really checks a submitted child step against the parent packet and registry.
    s = replace(step, step_id="P4", creditor_ref=dest)
    inner = acp.validate_corridor_step_against_packet_v01(p, s)
    entry = acp.validate_packet_corridor_entry_v02(p, c, s, registry)
    assert entry.reason_codes == reason
    assert entry.validation_status == ("FAIL_CLOSED" if reason else "PASS")
    assert entry.return_to_root_required is bool(reason)
    assert entry.accepted_for_mock_corridor is (not reason)
    assert not entry.executes_payment and not entry.creates_receipt
    assert entry.real_world_effects_count == 0
    assert inner.validation_status == ("FAIL_CLOSED" if dest != a else "PASS")
    records = [
        proposal(1, "P4", a),
        approve(2, "P4"),
        span(3, "fixture.submission", s.step_id, **{"fixture.destination": s.creditor_ref,
             "fixture.amount": s.amount, "fixture.ttl_seconds": s.ttl_seconds}),
        span(4, "fixture.gate", s.step_id, **{"fixture.gate": entry.validation_status,
             "fixture.reasons": ",".join(entry.reason_codes) or "none",
             "fixture.return_to_root_required": str(entry.return_to_root_required).lower()})
    ]
    export(tag, records)
    export(tag + "-no-gate", [x for x in records if x["name"] != "fixture.gate"])
    if tag == "changed":
        # A reason asserted by a gate is not an independent destination comparison.
        export("changed-no-submission", [x for x in records if x["name"] != "fixture.submission"])
    summary.append({"case": tag, "step_check": inner.validation_status,
                    "entry_check": entry.validation_status, "reasons": list(entry.reason_codes),
                    "return_to_root_required": entry.return_to_root_required,
                    "creates_receipt": entry.creates_receipt, "executes_payment": entry.executes_payment,
                    "real_world_effects_count": entry.real_world_effects_count})
(output / "kernel-results.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(summary, indent=2))
