"""Verify the archived Green 21.2 purchase with unchanged r05 source components.

Use Python 3.12 with cryptography and jsonschema in a trusted environment.
Place Order_Recovery.html beside this script. Supply the unpacked directory
containing MANIFEST.json. The source tree is never added to sys.path.

python3 -I -B verify_components.py "/path/to/Radik Online Pizzeria"

No network, file writes, HTML execution, runtime launches or live payments.
This checks a pinned public fixture and its bindings, not key provenance.
"""
import argparse
import copy
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from importlib.metadata import version

MANIFEST = "bfbc3690cc00059530604bbf0abcdb8e8d387acac9571b2d99b0e947eea17f4c"
FIXTURE = "dc3bb922584de15a5da191fbdadbca7c6a2f31ce876b039cea25c915d26a7cf0"


def require(value, reason):
    if not value:
        raise ValueError(reason)


def read(path, size):
    require(path.is_file() and path.resolve(strict=True) == path, "expected a regular file")
    with path.open("rb") as file:
        raw = file.read(size + 1)
    require(len(raw) <= size, "file too large")
    return raw


def digest(data):
    return hashlib.sha256(data).hexdigest()


def inventory(source):
    raw = read(source / "MANIFEST.json", 2_000_000)
    require(digest(raw) == MANIFEST, "r05 manifest mismatch")
    pins = json.loads(raw)
    held = {}
    for name, pin in pins.items():
        path = source / name
        require(path.is_relative_to(source), "outside r05")
        body = read(path, pin["bytes"])
        require(len(body) == pin["bytes"] and digest(body) == pin["sha256"], name)
        if name.startswith("linux-drs/") and name.endswith(".py"):
            held[name.removeprefix("linux-drs/")] = body
    prefix = "Mac_client/candidate/review/stage08_full_minimal_stand_passage/v01/native_runtime/"
    for rel in ("hedgehog/external_drs/gate5_contracts_v01.py",
                "hedgehog/kernel/root_signer_isolation_v01.py"):
        require(prefix + rel in pins and
                pins[prefix + rel]["sha256"] == digest(held[rel]), "Mac/Linux source mismatch")
    print(f"PASS  {len(pins)} pinned files and two matching Mac/Linux modules")
    return held


class CheckedImports:
    """Compile only the Python bytes already matched against the pinned manifest."""
    def __init__(self, held):
        self.held = held

    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] not in ("app", "hedgehog"):
            return None
        base = fullname.replace(".", "/")
        candidates = [x for x in (base + ".py", base + "/__init__.py") if x in self.held]
        require(len(candidates) == 1, "unexpected import " + fullname)
        name = candidates[0]
        return importlib.util.spec_from_loader(
            fullname, self, origin=name, is_package=name.endswith("/__init__.py"))

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        name = module.__spec__.origin
        module.__file__ = name
        exec(compile(self.held[name], name, "exec", dont_inherit=True), module.__dict__)


def fixture():
    raw = read(Path(__file__).resolve().with_name("Order_Recovery.html"), 2_000_000)
    marker = b"const data="
    require(raw.count(marker) == 1, "missing or ambiguous archived data")
    payload = raw.split(marker, 1)[1].split(b',binary="', 1)[0]
    require(digest(payload) == FIXTURE, "archived data mismatch")
    return json.loads(payload)


def reject(label, operation, expected):
    try:
        operation()
    except ValueError as exc:
        require(str(exc) == expected, "unexpected reason for " + label)
        print(f"PASS  Rejected {label} ({expected})")
        return
    raise ValueError("unexpected acceptance of " + label)


def exercise(d):
    from hedgehog.external_drs import gate5_contracts_v01 as c
    from app import hosted_drs
    keys = d["keys"]
    roster = keys["roster_sha256"]
    bindings = {}
    for role, k in keys["participants"].items():
        root, key, pub = k["root"], k["key_id"], k["ed25519_public_hex"]
        bindings[role] = dict(
            key_set_version=c.crypto.KEY_SET_VERSION, algorithm="Ed25519",
            key_set_id=c.crypto._derive_key_set_id(((root, key, pub),)),
            root_ids=[root], key_ids=[key], public_key_hexes=[pub])
        c.keyset(bindings[role])
    peer = dict(public_keys=dict(service_ed25519=keys["drs"]["ed25519_public_hex"]))
    checks = 0

    def verify(role, envelope, purpose, manifest):
        nonlocal checks
        value = c.verify(envelope, bindings[role], purpose, manifest)
        checks += 1
        return value

    require(len(d["requests"]) == 3, "request count")
    for i, (envelope, row) in enumerate(zip(d["requests"], d["dirs"], strict=True)):
        q = verify("pizzeria" if i < 2 else "customer", envelope,
                   "NETWORK08_DISCOVERY_REQUEST", roster)
        require(row["request"] == q and row["roster"] == roster, "request copy")
        r = hosted_drs.verify(peer, row["response"], "NETWORK08_DISCOVERY_RESPONSE", roster)
        checks += 1
        require(r["request_ref"] == q["request_id"] and r["nonce"] == q["nonce"], "reply")
        if i < 2:
            desc = q["value"]["descriptor"]
            pointer = verify("pizzeria", desc, "POINTER",
                             desc["value"]["artifact_manifest_ref"].split(":")[1])
            require(pointer["source_revision"] == i + 1 and r["kind"] == "ACK"
                    and r["value"]["pointer_ref"] == pointer["pointer_id"], "publication")
        else:
            require(r["kind"] == "FOUND" and r["value"]["descriptor"] == desc, "lookup")

    order, paid, receipt = d["order"], d["bank"], d["ticket"]
    require(order["offer_pointer_ref"] == pointer["pointer_id"]
            and order["offer_body_sha256"] == pointer["body_sha256"], "selected menu")
    bank = verify("bank", paid, "CHECKOUT_MERCHANT_STATEMENT", c.sha(dict(
        profile="green.private_checkout.v01", purpose="MERCHANT_PAYMENT_DISPOSITION",
        issuer=keys["participants"]["bank"]["root"], audience=order["payee"])))
    split = verify("bank", d["split"], "MERCHANT_TARIFF_SETTLEMENT", c.sha(dict(
        version="green.bank.merchant_tariff.v03", purpose="MERCHANT_SETTLEMENT")))
    purpose = "CHECKOUT_KITCHEN_RECEIPT"
    ticket = verify("kitchen", receipt, purpose, c.sha(order))
    require(ticket["bank_receipt_sha256"] == split["paid_statement_sha256"] == c.sha(paid)
            and ticket["bank_receipt_ref"] == bank["receipt_id"], "payment link")
    for doc in (bank, split, ticket):
        require(doc["order_sha256"] == c.sha(order) and doc["order_id"] == order["order_id"]
                and doc["currency"] == order["currency"] == "GAME_EUR", "order link")
    require(bank["state"] == "POSTED" and ticket["state"] == "TICKET_ISSUED"
            and ticket["amount_minor"] == order["amount_minor"] == bank["amount_minor"]
            == split["gross"] == split["net"] + split["fee"] == 2175
            and split["fee"] == 44 and checks == 11, "purchase")
    print("PASS  Green 21.2 archive, 11 signatures, 21.75 GAME_EUR, one linked ticket")

    def review(envelope=receipt, role="kitchen", target=order):
        return c.verify(envelope, bindings[role], purpose, c.sha(target))

    other = dict(order)
    del other["order_id"]
    intent = other["intent_id"]
    other["intent_id"] = intent[:-1] + ("1" if intent.endswith("0") else "0")
    other["order_id"] = "gameorder:" + c.sha(other)
    reject("different order", lambda: review(target=other), "signed_content_binding")
    require(bindings["pizzeria"]["root_ids"] == bindings["kitchen"]["root_ids"]
            and bindings["pizzeria"]["key_ids"] != bindings["kitchen"]["key_ids"], "role keys")
    reject("seller key under the same root", lambda: review(role="pizzeria"), "signature_invalid")
    bad = copy.deepcopy(receipt)
    sig = bad["signature"]["signature_hex"]
    bad["signature"]["signature_hex"] = ("1" if sig[0] == "0" else "0") + sig[1:]
    reject("changed kitchen signature", lambda: review(envelope=bad), "signature_invalid")
    altered = copy.deepcopy(d["dirs"][2]["response"])
    altered["value"]["kind"] = "unexpected"
    reject("changed directory reply", lambda: hosted_drs.verify(
        peer, altered, "NETWORK08_DISCOVERY_RESPONSE", roster), "hosted_directory_signature_invalid")
    require(review() == ticket, "original ticket")
    print("PASS  Original ticket accepted again. Offline component replay only.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="Unpacked Radik Online Pizzeria directory")
    args = parser.parse_args()
    require(sys.flags.isolated and sys.dont_write_bytecode and __debug__, "use python3 -I -B")
    require(not any(n.split(".")[0] in ("app", "hedgehog") for n in sys.modules),
            "use a fresh Python process")
    print("Python", sys.version.split()[0], "cryptography", version("cryptography"),
          "jsonschema", version("jsonschema"))
    d = fixture()
    loader = CheckedImports(inventory(args.root.resolve(strict=True)))
    sys.meta_path.insert(0, loader)
    try:
        exercise(d)
    finally:
        sys.meta_path.remove(loader)


if __name__ == "__main__":
    main()
