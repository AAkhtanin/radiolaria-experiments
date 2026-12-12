#!/usr/bin/env python3
"""Local JSON consistency check for Green world_cli.py --controlled, POSIX Python 3.10+.
Run with python3 -I -S -B check_green_pair.py [--brief] /absolute/path/to/closed/pair
Read-only. Offline. Use a trusted, stopped, private local run. No runtime imports.
Based on radiolaria-radik 9612f3a, source/network-19/application/app/{game_history,
world_service,fulfillment_supervisor}. No signature, ledger or provenance validation.
Use the native history reader too. Matching files can be fabricated together.
"""
import hashlib
import json
import os
import re
import stat
import sys


class Bad(Exception):
    pass


def need(ok, group):
    if not ok:
        raise Bad(group)


def obj(pairs):
    d = dict(pairs)
    need(len(d) == len(pairs), "duplicate JSON member")
    return d


def invalid(_):
    raise Bad("invalid JSON number")


def parse(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=obj, parse_constant=invalid)


def same(a, b):
    def norm(x):
        return json.dumps(x, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return norm(a) == norm(b)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def local(root):
    # Traverse using directory descriptors and fixed filenames only. Ref paths
    # from JSON are compared as data and never passed to the operating system.
    need(os.name == "posix" and root.startswith("/"), "absolute POSIX path required")
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    parts = [x for x in root.split("/") if x]
    need(parts and not {".", ".."}.intersection(parts), "unsafe root")
    fd = os.open("/", flags | os.O_DIRECTORY)
    try:
        for part in parts:
            child = os.open(part, flags | os.O_DIRECTORY, dir_fd=fd)
            os.close(fd)
            fd = child
        games = sorted(x for x in os.listdir(fd) if x.startswith("game_"))
        need(len(games) == 2 and all(re.fullmatch("game_[a-f0-9]{32}", g)
                                     for g in games), "expected two game directories")

        def read(name):
            pieces = name.split("/")
            need(all(x and x not in (".", "..") for x in pieces), "invalid local path")
            cur = os.dup(fd)
            try:
                for part in pieces[:-1]:
                    child = os.open(part, flags | os.O_DIRECTORY, dir_fd=cur)
                    os.close(cur)
                    cur = child
                info = os.stat(pieces[-1], dir_fd=cur, follow_symlinks=False)
                need(stat.S_ISREG(info.st_mode), "regular files only")
                with os.fdopen(os.open(pieces[-1], flags, dir_fd=cur), "rb") as f:
                    st = os.fstat(f.fileno())
                    need(os.path.samestat(st, info) and stat.S_ISREG(st.st_mode)
                         and st.st_nlink == 1 and 0 < st.st_size <= 16*1024*1024,
                         "file identity, link or size limit")
                    raw = f.read(st.st_size + 1)
                    need(len(raw) == st.st_size, "file size changed")
                    return raw
            finally:
                os.close(cur)
        return check(games, read)
    finally:
        os.close(fd)


def digest(value):
    return sha(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode())


def controls(d, cut, oid, receipt):
    h = cut["receipt_sha256"]
    need(re.fullmatch("[0-9a-f]{64}", h) and d["order_id"] == cut["order_id"] == oid
         and cut["after_durable_commit"] is True and cut["response_sent"] is False
         and d["original_receipt_sha256"] == d["duplicate_receipt_sha256"] == h == digest(receipt),
         "lost reply and duplicate digest")
    items = d["controls"]
    need(len(items) == 2 and {x["field"] for x in items} == {"amount_minor", "payee"}
         and all(x["state"] == "REFUSED_ORDER_ID_CONFLICT" for x in items),
         "changed request accepted")


def epochs(read, owner, status):
    a, b = [read(owner + "/epoch_" + i + "_result.json") for i in ("1", "2")]
    need(a["status"] == status and b["status"] == "CLOSED", "epoch status")
    return a["snapshot"], b["snapshot"]


def native(row):
    p = row["native_proof"]
    need(same(p["executor_starts"], 1) and p["root"]["result"]["decision"] == "ACCEPT"
         and p["packet_id"] == row["receipt"]["value"]["packet_ref"]
         and p["receipt"]["payload"]["mock_execution_status"] == "PASS"
         and same(p["receipt"]["payload"]["real_world_effects_count"], 0),
         "simulated effect record")
    return p


def game(folder, row, fetch):
    wid = "gameshift:" + folder[5:]
    def read(name):
        return parse(fetch(folder + "/" + name))

    def pinned(key, name):
        path = folder + "/" + name
        raw = fetch(path)
        need(same(row[key], {"path": path, "sha256": sha(raw), "size_bytes": len(raw)}),
             "catalog digest")
        return parse(raw)

    r = pinned("result_ref", "result.json")
    closure = pinned("closure_ref", "closure.json")
    request = pinned("request_ref", "bank/wire_epoch_1/received_001.json")
    need(wid == row["world_id"] == r["run_id"] and row["state"] == "CLOSED"
         and row["build_id"] == r["build_id"] and r["controlled_owner_input"] is True
         and r["status"] == "PASS_PIZZERIA_FULFILLMENT_ROUTE", "game identity or status")
    procs = closure["processes"]
    names = {"customer", "pizzeria", "drs", "bank1", "bank2", "kitchen1", "kitchen2"}
    need(closure["all_reaped"] is True and same(procs, r["processes"])
         and len(procs) == len(names) and {p["name"] for p in procs} == names
         and all(p["reaped"] is True and p["group_closed"] is True
                 and same(p["exit_code"], 0) for p in procs), "process closure")
    ids = {p["name"]: p["pid"] for p in procs}
    need(all(type(pid) is int and pid > 0 for pid in ids.values())
         and all(ids[x+"1"] != ids[x+"2"] for x in ("bank", "kitchen")), "restart IDs")
    c = read("customer/fulfillment_result.json")
    orders, rec = c["orders"], c["receipts"]
    first, second = orders
    oid = first["order_id"]
    need(oid != second["order_id"] and first["run_id"] == second["run_id"] == wid
         and same(first["amount_minor"], 2400) and first["currency"] == "GAME_EUR"
         and same(r["orders"], orders) and same(r["accepted_receipts"], rec)
         and request["kind"] == "REQUEST" and request["value"]["value"]["op"] == "POST"
         and same(request["value"]["value"]["order"], first), "original order")
    a, b = epochs(read, "bank", "CLOSED_ACK_WITHHELD_AFTER_COMMIT")
    cut = read("bank/ack_cut.json")
    account = b["account"]
    need(a["run_id"] == b["run_id"] == wid and same(a["account"], account)
         and same(cut["account"], account) and same(account, dict(balance_minor=600,
             total_debit_minor=2400, debits=1, currency="GAME_EUR"))
         and same(a["orders"], b["orders"][:1]) and len(b["orders"]) == 2,
         "bank restart or balance")
    notices = read("pizzeria/game_result.json")["notices"]
    need(len(notices) == len(rec) == 2, "receipt count")
    for order, receipt, ledger, state in zip(orders, rec, b["orders"], ("POSTED", "REFUSED")):
        notice, = [x for x in notices if same(x["order"], order)]
        need(same(order, ledger["order"]) and same(order, receipt["order"])
             and receipt["state"] == ledger["state"] == state
             and same(receipt["receipt"], ledger["receipt"])
             and same(receipt["receipt"], notice["receipt"])
             and notice["fulfillment"] is False
             and all(x["review"]["result"]["decision"] == "ACCEPT" for x in (receipt, notice)),
             "bank receipt consumption")
    native(b["orders"][0])
    need(b["orders"][1]["native_proof"] is None
         and rec[1]["receipt"]["value"]["reason"] == "INSUFFICIENT_GAME_FUNDS", "bank refusal")
    d = read("customer/duplicate_controls.json")
    controls(d, cut, oid, rec[0]["receipt"])
    need(same(d, r["duplicate_controls"]), "bank duplicate summary")
    k, z = epochs(read, "kitchen", "CLOSED_KITCHEN_ACK_WITHHELD")
    cut = read("kitchen/ack_cut.json")
    controls(read("customer/kitchen_duplicate_controls.json"), cut, oid, c["kitchen_receipts"][0]["receipt"])
    need(all(same(x["counts"], dict(tickets=1, reservations=1)) for x in (k, z, cut))
         and same(k["orders"], z["orders"]) and same(k["tickets"], z["tickets"]),
         "kitchen restart")
    ticket, = z["tickets"]
    item, = z["orders"]
    consumed, = c["kitchen_receipts"]
    proof = native(item)
    need(same(c["kitchen_receipts"], r["kitchen_receipts"])
         and all(same(x["order"], first) and same(x["bank_receipt"], rec[0]["receipt"])
                 and x["state"] == "TICKET_ISSUED" for x in (item, consumed))
         and same(item["receipt"], consumed["receipt"])
         and consumed["review"]["result"]["decision"] == "ACCEPT"
         and ticket["order_id"] == oid and same(ticket["body"], proof["effect_core"])
         and ticket["ticket_id"] == cut["ticket_id"] == item["receipt"]["value"]["ticket_id"],
         "kitchen receipt consumption")
    refused = read("customer/kitchen_refusals.json")
    need(refused["order_id"] == second["order_id"] and refused["ticket_created"] is False
         and all(refused[x]["state"] == "REFUSED_PAYMENT" and refused[x]["receipt"] is None
                 for x in ("wrong_paid_receipt", "bank_refusal")), "kitchen refusal")
    need(same(r["initial_balance_minor"], 3000) and same(r["final_balance_minor"], 600)
         and all(same(r[x], 1) for x in ("kitchen_tickets","game_debits",
                  "kitchen_native_effects","native_bank_effects"))
         and all(same(r[x], 0) for x in ("model_calls","provider_calls","auth_calls",
                  "real_bank_actions","real_orders")), "game summary")
    return ids["bank1"], dict(result_sha256=row["result_ref"]["sha256"],
        closure_sha256=row["closure_ref"]["sha256"], debits=account["debits"],
        balance=account["balance_minor"], tickets=z["counts"]["tickets"],
        withheld=sum(x is False for x in (read("bank/ack_cut.json")["response_sent"], cut["response_sent"])),
        refused=sum(x["state"]=="REFUSED" for x in rec),
        bank_receipt_sha256=digest(rec[0]["receipt"]), kitchen_receipt_sha256=digest(item["receipt"]))


def check(games, fetch):
    index = parse(fetch("world_index.json"))
    a, b = index["worlds"]
    need(index["version"] == "green.world_catalog.v01"
         and sorted([a["folder"], b["folder"]]) == games and a["build_id"] == b["build_id"]
         and a["build_id"] and index["selected"] == b["world_id"], "pair index")
    # Choose names from the enumerated allowlist, never from a JSON path.
    fa, fb = games if games[0] == a["folder"] else games[::-1]
    _, left = game(fa, a, fetch)
    pid, right = game(fb, b, fetch)
    denial = parse(fetch(fb + "/bank/historical_request_refusal.json"))
    before = denial["before"]
    need(denial["from_world"] == a["world_id"] and denial["to_world"] == b["world_id"]
         and denial["status"] == "REFUSED_OLD_ROLE_REQUEST" and denial["reason"] == "signature_invalid"
         and denial["observed_process_id"] == pid
         and denial["source_sha256"] == a["request_ref"]["sha256"]
         and denial["source_size_bytes"] == a["request_ref"]["size_bytes"]
         and same(before, denial["after"]) and before["orders"] == []
         and same(before["account"]["balance_minor"], 3000)
         and all(same(x, 0) for x in (before["account"]["debits"], denial["new_debits"],
                                     denial["new_orders"])), "cross-world refusal")
    summary = parse(fetch("lifecycle_result.json"))
    need(same(summary["game_results"], ["PASS_PIZZERIA_FULFILLMENT_ROUTE"]*2)
         and all(same(summary[k],0) for k in ("model_calls","provider_calls","new_history_Work"))
         and summary["status"] == "PASS_CONTROLLED_WORLD_LIFECYCLE"
         and summary["world_A"] == a["world_id"] and summary["world_B"] == b["world_id"]
         and summary["old_request_disposition"] == denial["reason"]
         and same(summary["bank_debits"], 2) and same(summary["kitchen_tickets"], 2)
         and summary["history_A_unchanged"] is True, "pair summary")
    return dict(format="green-pair-local-v1", evidence="unsigned_json_consistency",
                games=[left,right], old_request=denial["reason"], new_debits=denial["new_debits"])


def main():
    brief = len(sys.argv)==3 and sys.argv[1]=="--brief"
    if not brief and len(sys.argv) != 2:
        print("Usage: python3 -I -S -B check_green_pair.py [--brief] /absolute/path/to/closed/pair")
        return 2
    try:
        report = local(sys.argv[-1])
    except Bad as err:
        print("NOT VERIFIED:", str(err),file=sys.stderr)
        return 1
    except Exception:
        print("NOT VERIFIED: unreadable, incomplete or unexpected evidence format",file=sys.stderr)
        return 1
    if brief:
        print(json.dumps(report,sort_keys=True,separators=(",",":")))
        return 0
    print("JSON consistent: 2 closed games, 2 simulated debits, 2 simulated tickets,")
    print("4 withheld replies, 2 unpaid orders refused, 1 cross-world refusal.")
    print("Authenticated origin, signatures, ledger contents and live execution not verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
