"""Builds the SLH-DSA wallet's test transactions: two deterministic SLH-DSA-SHA2-128s TEST keys,
FIPS 205 signatures over the intents (signer/, RustCrypto slh-dsa 0.2.0, pure mode, empty
context), full ScriptContexts, and each case's expected result from a model of the validator.
Writes tests/cases.json, tests/expected.json and tests/keys.json.

    cargo build --release --manifest-path signer/Cargo.toml
    python3 tests/make_vectors.py
"""
import json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "offchain")]
from pdata import Constr, encode, intent
from context import *

DOMAIN = b"cardanochest/slh-dsa-wallet/v1"
SIGNER = os.path.join(HERE, "..", "signer", "target", "release", "slh-signer")

def sign(label, msgs):
    out = subprocess.run([SIGNER, "sign", label], input="".join(m.hex() + "\n" for m in msgs),
                         capture_output=True, text=True, check=True).stdout.split()
    return bytes.fromhex(out[0]), [bytes.fromhex(s) for s in out[1:]]

def verify_all(triples):
    out = subprocess.run([SIGNER, "verify"], input="".join(" ".join(x.hex() for x in t) + "\n" for t in triples),
                         capture_output=True, text=True, check=True).stdout.split()
    return [x == "true" for x in out]

def model_needs(pk, ctx):
    """The validator's decision: True/False, or the (pk, msg, sig) whose FIPS 205 check decides it."""
    info, redeemer, sinfo = ctx.fields
    if sinfo.tag != 1: return False
    own, inputs = sinfo.fields[0], info.fields[0]
    cred = lambda i: i.fields[1].fields[0].fields[0]
    own_in = [i for i in inputs if i.fields[0] == own]
    if not own_in: return False
    first = next(i for i in inputs if cred(i) == cred(own_in[0]))
    if first.fields[0] != own: return True
    if not isinstance(redeemer, bytes) or len(redeemer) != 7856: return False
    return (pk, intent(DOMAIN, [i.fields[0] for i in inputs], info.fields[2]), redeemer)

TXID, FOREIGN_TXID = b"\xaa" * 32, b"\xbb" * 32
WALLET, STAKE, PAYEE, THIEF, OTHER_SCRIPT = b"\xab" * 28, b"\x5a" * 28, b"\xcc" * 28, b"\xee" * 28, b"\x01" * 28
wallet_addr = address(script_cred(WALLET), vk_cred(STAKE))
def wallet_in(n, ada): return tx_in(out_ref(TXID, n), output(wallet_addr, lovelace(ada * 1_000_000)))
def key_out(key, lovelace_): return output(address(vk_cred(key)), lovelace(lovelace_))
def wallet_out(lovelace_): return output(wallet_addr, lovelace(lovelace_))
def ctx(inputs, outputs, own_n, redeemers):
    own = out_ref(TXID, own_n)
    reds = [(spend_purpose(out_ref(TXID, n)), r) for n, r in sorted(redeemers.items())]
    return spending_context(tx_info(inputs, outputs, 700_000, reds, b"\xdd" * 32), redeemers[own_n], own)

if __name__ == "__main__":
    pay_in = [wallet_in(0, 50)]
    pay_out = [key_out(PAYEE, 10_000_000), wallet_out(39_300_000)]
    cons_in = [wallet_in(1, 20), wallet_in(2, 30), wallet_in(3, 40)]
    cons_out = [wallet_out(89_300_000)]
    pk_a, (sig_pay, sig_cons) = sign("wallet", [intent(DOMAIN, [i.fields[0] for i in pay_in], pay_out),
                                                intent(DOMAIN, [i.fields[0] for i in cons_in], cons_out)])
    pk_b, _ = sign("other", [])
    tampered = bytearray(sig_pay); tampered[4000] ^= 1
    foreign = tx_in(out_ref(FOREIGN_TXID, 0), output(address(vk_cred(THIEF)), lovelace(2_000_000)))
    other_script = tx_in(out_ref(TXID, 0), output(address(script_cred(OTHER_SCRIPT)), lovelace(5_000_000)))
    not_spending = ctx(pay_in, pay_out, 0, {0: sig_pay}); not_spending.fields[2] = Constr(0, [WALLET])
    cases = [
        ("pay", pk_a, ctx(pay_in, pay_out, 0, {0: sig_pay})),
        ("pay-tampered-signature", pk_a, ctx(pay_in, pay_out, 0, {0: bytes(tampered)})),
        ("pay-changed-amount", pk_a, ctx(pay_in, [key_out(PAYEE, 11_000_000), wallet_out(38_300_000)], 0, {0: sig_pay})),
        ("pay-extra-output", pk_a, ctx(pay_in, pay_out + [key_out(THIEF, 1_000_000)], 0, {0: sig_pay})),
        ("pay-added-input", pk_a, ctx(pay_in + [foreign], pay_out, 0, {0: sig_pay})),
        ("pay-other-wallet", pk_b, ctx(pay_in, pay_out, 0, {0: sig_pay})),
        ("consolidate-first-input", pk_a, ctx(cons_in, cons_out, 1, {1: sig_cons, 2: b"", 3: b""})),
        ("consolidate-second-input", pk_a, ctx(cons_in, cons_out, 2, {1: sig_cons, 2: b"", 3: b""})),
        ("consolidate-third-input", pk_a, ctx(cons_in, cons_out, 3, {1: sig_cons, 2: b"", 3: b""})),
        ("consolidate-first-input-unsigned", pk_a, ctx(cons_in, cons_out, 1, {1: b"", 2: b"", 3: b""})),
        ("defer-to-another-script", pk_a, ctx([other_script] + cons_in[:1], cons_out, 1, {1: b""})),
        ("not-a-spend", pk_a, not_spending),
    ]
    needs = {cid: model_needs(pk, c) for cid, pk, c in cases}
    pending = [(cid, v) for cid, v in needs.items() if isinstance(v, tuple)]
    for (cid, _), ok in zip(pending, verify_all([v for _, v in pending])): needs[cid] = ok
    json.dump({"cases": [{"id": cid, "args": [{"bytes": pk.hex()}, {"cbor": encode(c).hex()}]} for cid, pk, c in cases]},
              open(os.path.join(HERE, "cases.json"), "w"), indent=0)
    json.dump(needs, open(os.path.join(HERE, "expected.json"), "w"), indent=1)
    json.dump({"wallet_key": pk_a.hex(), "other_key": pk_b.hex(),
               "note": "Deterministic SLH-DSA-SHA2-128s TEST keys from signer/ (labels 'wallet' and 'other'). Never use them for funds."},
              open(os.path.join(HERE, "keys.json"), "w"), indent=1)
    print(len(cases), "cases;", sum(needs.values()), "expected accepted:", [k for k, v in needs.items() if v])
