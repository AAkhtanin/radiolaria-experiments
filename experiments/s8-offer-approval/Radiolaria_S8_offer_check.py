"""Radiolaria | Can the same three approvals refer to different purchases?

Independent illustration for the proposed atomic S8 variant, 11 December 2026.
From a trusted LF checkout of https://github.com/AAkhtanin/hedgehog-os
at 0012aa19568e852d68498813a90a1f8854e09fb2, run
    python3 -I -B /path/to/Radiolaria_S8_offer_check.py
Tested with CPython 3.12.16, jsonschema 4.26.0 and cryptography 50.0.0.

The buyer's test policy P3 requires approval of the applicable offer. Only v7
(12 months) is open. v6 was six months at the same price. Each fixture has a
fixed EUR 100 payment and a fixed 60/40 split. A and B reference v7 throughout.
The only variable in the decisions is Purchasing's synthetic evidence reference.
The fixture interprets "agreement:vN" as the supplier offer, never the split.

First, ask the unmodified host to dispatch every test, even if Purchasing's
reference was already stale at preparation. Then apply P3 before preparation
in a separate series. P3 and the choice of digest inputs are application code.
The supplied reference is an experimental label, not authenticated evidence.
The host sees a digest. It cannot decide which supplier offer governs.

Every test uses fresh mock state. The unit observed is one executor start.
The two shares are metadata. There is no account ledger, real payment, R10
approval, licence acceptance, R2 audit record or distributed commit here.
Prepared with ChatGPT assistance. No repository edits required.
"""
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import sys
import json

if not __debug__:
    raise SystemExit("Run with assertions enabled (no -O).")
root = Path.cwd()
for name, expected in {
    "demo/run_action_packet_portability_v01.py": "82be33d8420e4e106203898e709399230f6d7f64d4b8243e94269bec828f88cb",
    "demo/work_composition_mock_capabilities_v01.py": "f02da370499fccddf88bb2dbdbd9fe6e2a33fa4143bf205a59770f9f84bb2731",
    "hedgehog/work_execution_host_v01.py": "56b7ba85e8612df517d566418fa60a2512bcf9f6707877618a3d846010e6071b",
    "hedgehog/action_commit_packet_v02.py": "e24b8c4bd3284c4b9db8944e2a9c268d26816956880ffb0700700bbf3fdc59ac",
    "hedgehog/kernel/multiroot_v01.py": "e29137031417927e98c86b808e8e3897987a32ff953bbd6adcd6b4a7367e03ff",
}.items():
    file = root / name
    if not file.is_file() or sha256(file.read_bytes()).hexdigest() != expected:
        raise SystemExit("Check the pinned checkout and current directory: " + name)
sys.path.insert(0, str(root))
from hedgehog import action_commit_packet_v02 as acp
from hedgehog.kernel import multiroot_v01 as mr

from demo import run_action_packet_portability_v01 as demo

TX = "transaction:u1:payment"
A, B, P = OWNERS = ("root:A", "root:B", "root:Purchasing")


def decision(owner, state="ACCEPTED", rev=7, tx=TX):
    # Rebuild each independent fixture from inputs. Revision references are opaque
    # to MultiRoot. They are neither signatures nor verified approvals.
    return mr.build_root_decision_envelope_v01(
        transaction_id=tx, root_id=owner, root_decision_id=f"decision:{owner}:001",
        source_decision_ref=f"source:{owner}:001", outcome_class=state,
        reason_code=f"reason:{state.lower()}",
        selected_subject_id=f"subject:{owner}:001" if state == "ACCEPTED" else None,
        evidence_refs=(f"agreement:v{rev}",), cross_root_input_refs=())


def record(decisions, required=OWNERS):
    out = mr.build_transaction_outcome_envelope_v01(
        transaction_id=TX, expected_root_ids=required, root_decisions=decisions,
        cross_root_evidence_refs=())
    report = mr.validate_multiroot_v01(out)
    assert report.errors == () and out.outcome_status == report.final_status
    for obj in (out, report):
        assert obj.permission_creation_count == obj.authority_transfer_count == 0
        assert obj.real_world_effects_count == 0 and not obj.super_root_created
    return out, report


def terms(c, months, outcome, *, summary_only=False):
    template = c.dependency_candidate.dependency_records[0]
    # Compare two business representations using the same serialization.
    # The choice of representation, terms and observation comes from the fixture.
    decision_record = (mr.validate_multiroot_v01(outcome).validation_id
                       if summary_only else outcome.outcome_id)
    material = {"creditor": c.source_packet.scope.creditor_ref,
                "slot": c.source_packet.scope.payment_slot_ref,
                "currency": "EUR", "amount": "100", "shares": [60, 40],
                "purchasing_policy": "P3", "licence_months": months,
                "decision_record": decision_record}
    raw = json.dumps(material, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = sha256(raw).hexdigest()
    common = dict(dependency_id=template.dependency_id, evidence_ref=template.evidence_ref,
                  freshness_policy_id=template.freshness_policy_id,
                  source_provenance_refs=template.source_provenance_refs)
    times = dict(valid_from_utc=c.temporal_authority.issued_at_utc,
                 valid_to_utc=c.temporal_authority.expires_at_utc)
    envelope = acp.build_action_dependency_time_envelope_id_v01(content_sha256=digest, **common, **times)
    entry = acp.build_dependency_set_candidate_record_v01(**common, dependency_class=template.dependency_class,
        content_sha256=digest, requirement_class="MANDATORY", time_envelope_id=envelope,
        expected_accepting_local_root_id=c.owning_local_root_id)
    args = dict(**common, **times, time_envelope_id=envelope, observed_content_sha256=digest,
                observed_at_utc=c.evaluation_time+4, observation_context_id="context:u1:dispatch")
    return acp.build_dependency_set_candidate_v01(dependency_records=(entry,)), args


def prepare(c, dep):
    admitted = demo.mocks.admit_payment_v01(c, "host:u1:payment")
    # The demo supplies the subject, resource and mock capability. Build a NEW
    # native EUR 100 candidate before Root review. No authorized packet is edited.
    q = acp.build_action_consequential_effect_parameters_profile_v01(
        amount_decimal="100", currency_code="EUR", quantity_decimal=None, parameter_records=())
    inputs = tuple(acp.build_action_effect_parameter_record_v01(parameter_name=n, value_type=k, value=v)
        for n,k,v in (("amount","DECIMAL",q.amount_decimal), ("currency","TEXT",q.currency_code),
                      ("payment_slot_ref","REFERENCE",c.business_object_identity.business_object_ref)))
    names = ("transaction_id owning_local_root_id canonical_permission_ref selected_canonical_action "
             "normalized_subject_scope normalized_target_scope normalized_permission_scope adapter_binding "
             "temporal_authority authority_policy business_object_identity evaluation_time "
             "evaluation_time_source evaluation_context_id")
    native = acp.build_native_action_commit_packet_v01(**{k:getattr(c,k) for k in names.split()},
        dependency_candidate=dep, admitted_capability=admitted, inputs=inputs, consequential_effect_parameters=q)
    return demo.authorize_and_prepare_action_v01(native, admitted, inputs)


def snapshot(rev):
    out, report = record((decision(A), decision(B), decision(P, rev=rev)))
    assert report.final_status == "PASS"
    return out, report


def purchasing_matches(out, governing):
    # A local check of one P3 condition. The caller supplies the applicable offer.
    # A and B fund their shares. Purchasing approves the offer, without a debit.
    if governing is None:
        return False
    return any(d.root_id == P and d.outcome_class == "ACCEPTED" and
               d.evidence_refs == (f"agreement:v{governing}",) for d in out.root_decisions)


def run(initial, current, *, summary=False, apply_policy=False):
    c = demo.build_legacy_payment_candidate_v01()
    assert c.transaction_id == TX
    before, r0 = snapshot(initial)
    after, r1 = snapshot(current)
    assert r0 == r1 and before.root_decisions[:2] == after.root_decisions[:2]
    assert (before.outcome_id == after.outcome_id) == (initial == current)
    assert purchasing_matches(before, 7) == (initial == 7)
    assert not purchasing_matches(before, None)
    method = "summary" if summary else "full"
    stage = "P3+host" if apply_policy else "host-only"
    label = f"{stage:9} {method:7} v{initial} -> v{current}"
    if apply_policy and not purchasing_matches(before, 7):
        # This is explicitly an application decision. No host result is inferred.
        print(label, "skipped before preparation (P3): v6 approved, v7 required")
        return None, None
    dep, args0 = terms(c, 12, before, summary_only=summary)
    p = prepare(c, dep)
    assert p.root_bound.canonical_projection.transaction_id == TX
    assert p.observations == (acp.build_action_dependency_current_observation_v01(**args0),)
    assert acp.validate_mandatory_dependency_local_root_acceptance_v01(p.root_bound) == (True, ())
    _, args1 = terms(c, 12, after, summary_only=summary)
    now = acp.build_action_dependency_current_observation_v01(**args1)
    assert acp.validate_action_dependency_current_observation_v01(now) == (True, ())
    assert (now == p.observations[0]) == (summary or initial == current)
    observations = (now,)
    p = replace(p, observations=observations)
    packet = p.root_bound.packet_identity.packet_id
    check = acp.inspect_action_packet_present_eligibility_v01(
        p.registry, packet_id=packet, corridor=p.corridor, corridor_step=p.corridor_step,
        current_dependency_observations=observations, logical_time_bridge=p.bridge,
        evaluation_time=c.evaluation_time+4, evaluation_time_source="u1.controlled_utc",
        evaluation_context_id="context:u1:dispatch",
        action_packet_transition_registry_profile=demo.transition_registry.build_action_packet_transition_registry_profile_v01())
    assert check.historical_state.lifecycle_state == "PENDING_FULFILLMENT"
    assert check.historical_result_unchanged and check.adapter_calls == check.real_world_effects_count == 0
    assert not check.creates_authority and not check.creates_permission
    start = len(demo.mocks.observed_mock_calls_v01())
    host = demo.host_for_prepared_action_v01(p)
    initial_registry = host.registry
    caught = None
    # Always attempt dispatch for every prepared packet, regardless of inspection.
    try:
        _, result = demo.dispatch_prepared_action_v01(p, host)
    except ValueError as e:
        caught = str(e)
    events = demo.mocks.observed_mock_calls_v01()[start:]
    starts = [evt for evt in events if evt[0].startswith("EXECUTOR_STARTED")]
    expected = summary or initial == current
    assert check.present_executable == expected and len(starts) == int(expected)
    if expected:
        assert caught is None and check.reason_codes == ()
        attempt = result.action_packet_fulfillment_attempt_contexts[-1]
        assert attempt.attempt_evidence.outcome_class == "CONSUMED" and attempt.receipt is not None
        assert attempt.attempt_evidence.adapter_call_count == 1
        values = {field.parameter_name: field.value for field in starts[0][2]}
        assert values["amount"] == "100" and values["currency"] == "EUR"
    else:
        assert caught == "host_current_action_not_executable" and not events
        assert host.registry is initial_registry
        code = "current_dependency_observation_mismatch"
        assert check.reason_codes == (code,)
    print(label, f"starts={len(starts)}", *check.reason_codes or ("CONSUMED",))
    return packet, len(starts)


def main():
    stale, rs = snapshot(6)
    valid, rv = snapshot(7)
    assert rs == rv and stale.outcome_id != valid.outcome_id
    print("MultiRoot", rs.final_status, "shared validation_id", rs.validation_id)
    print("Purchasing v7 outcome_id", valid.outcome_id)
    print("Purchasing v6 outcome_id", stale.outcome_id)
    print("Fixed offer v7, EUR 100, shares 60/40. Purchasing at preparation -> dispatch.")
    cases = ((7, 7), (7, 6), (6, 6), (6, 7))
    coarse = [run(x, y, summary=True) for x, y in cases]
    full = [run(x, y) for x, y in cases]
    guarded = [run(x, y, apply_policy=True) for x, y in cases]
    assert [n for _, n in coarse] == [1, 1, 1, 1]
    assert [n for _, n in full] == [1, 0, 1, 0]
    assert [n for _, n in guarded] == [1, 0, None, None]
    assert len({p for p, _ in coarse}) == 1
    assert full[0][0] == full[1][0] and full[2][0] == full[3][0]
    assert len({p for p, _ in full + coarse}) == 3
    assert guarded[:2] == full[:2]
    print("OK. 10 host dispatch attempts, 2 local rejections before preparation.")
    print("Independent mock payments only. No split settlement.")


if __name__ == "__main__":
    main()
