# cardano-slh-dsa-wallet

**Current version: [v3, the BIKES wallet](#v3-the-bikes-wallet)** (domain tag `BIKES/slh-dsa-wallet/v3`), run on preprod on 10 December 2026. **[v4](#v4-gated-on-the-quantum-canary)** (`BIKES/slh-dsa-wallet/v4`, preprod 11 December 2026) adds an Ed25519 path that works only while the BIKES quantum canary is unclaimed: a spend on it cost 0.243 tADA against 0.910 on the SLH-DSA path. Use v3 for a wallet that should never have a classical path. v1 and v2 below are unchanged.

A post-quantum wallet for Cardano built on **SLH-DSA (FIPS 205)**: a final NIST standard, stateless, with security that rests only on hash functions. Funds sit at a Plutus V3 script tied to one SLH-DSA-SHA2-128s key, with a reusable address, and are spent with a FIPS 205 signature. It works today, with no new builtins.

**Cost:** 0.303 ADA to execute a spend (2.03B CPU and 2.72M memory, 20% and 16% of a transaction's limits; 2,719-byte script with its key), measured with a full ScriptContext on improve.blue's `uplc-judge` and its pinned PV11 cost model. A whole spend cost 0.89 ADA in fees on Cardano's preprod testnet, most of it for the 7,856-byte signature's size (below).

**v2** makes the same key the wallet's stake credential and DRep credential too, and also signs the fee and the validity range. On preprod it registered, delegated, withdrew, voted and deregistered, at about 0.9 ADA a transaction ([below](#v2-one-post-quantum-key-for-spending-stake-and-drep)).

The signature check is cardanobikes' verifier from improve.blue's [plutus-slh-dsa](https://github.com/Ryun1/improve.blue/tree/main/challenges/plutus-slh-dsa) challenge (submission `cardanochest-shared-prefix`), spliced in unchanged. Not audited as a wallet; the verifier itself had a separate audit (see Limits). The keys in the tests are deterministic test keys.

## How it works

| | |
|---|---|
| Script | `wallet(pk)(ctx)`, hand-written UPLC, parameterized by the wallet's 32-byte public key (PK.seed ‖ PK.root). Each wallet is its own script |
| Address | The wallet script as payment credential, with any stake credential |
| Datum | None needed |
| Redeemer | On the wallet's first input in the transaction: the 7,856-byte FIPS 205 signature. On its other inputs: anything, such as an empty byte string |
| Signed message | `blake2b_256("cardanochest/slh-dsa-wallet/v1" ‖ serialiseData(input references) ‖ serialiseData(outputs))`, signed in FIPS 205 pure mode with an empty context, so over `0x00 ‖ 0x00 ‖ message` |

- **What gets signed.** The validator rebuilds the message from its ScriptContext: every input reference (unique and spent once, so a signature can't be replayed) and every output (so nobody can redirect the funds or add an output). It can't be the transaction id: the body commits to the redeemer through `script_data_hash`, and the redeemer carries the signature. The message has the same shape as in cardanobikes' other wallets, with its own domain tag.
- **One signature check per transaction.** Only the wallet's first input, in the ledger's input order, checks the signature. The wallet's other inputs pass because an earlier input from the same script exists. The ledger runs every input's script, so the transaction is only valid if that first one passes. Merging three deposits costs 0.306 + 0.003 + 0.003 ADA.
- **Stateless and many-time.** Unlike WOTS+C or LMS, SLH-DSA keeps no state, so the same key and address sign again and again with no counter to track.

## Computing what to sign

`offchain/pdata.py` encodes Plutus Data exactly as the `serialiseData` builtin does and computes the message from a transaction's input references and outputs; `offchain/context.py` builds those values in the ledger's Plutus V3 shape. `tests/check_builder.py` checks both against a ScriptContext traced from Aiken, byte for byte. The 32-byte message is then signed by any FIPS 205 implementation in pure mode with an empty context. `signer/` is a small Rust tool doing that with RustCrypto's `slh-dsa`, the crate improve.blue's judge harness uses.

## When CIP-0206 ships

[CIP-0206](https://github.com/cardano-foundation/CIPs/tree/master/CIP-0206) (*ML-DSA and SLH-DSA Signature Verification Builtins*, by Quantova, status Proposed) adds `verifySlhDsaSignature` as a Plutus builtin. It covers this exact parameter set (SLH-DSA-SHA2-128s, algorithm id `0x0004`) in the same mode, pure with an empty context. Its keys and signatures carry a 4-byte versioned header: `01 0004 01` for a key, `01 0004 02` for a signature.

Once a hard fork adds the builtin, the wallet's in-script verifier can be swapped for it, with the script prepending those headers. The keys and signatures a wallet produces stay the same. The script, and so the address, would change, so funds would move once.

## Tests

`tests/make_vectors.py` signs the messages with two deterministic test keys, builds full ScriptContexts, and gets each case's expected result from a Python model of the validator, whose FIPS 205 checks come from `signer/`. The judge agrees on all 12:

| Case | Result | CPU | Memory | Execution fee |
|---|---|---|---|---|
| Pay 10 ADA, change back to the wallet | Accepted | 2.03B | 2.72M | 0.3028 ADA |
| Merge 3 deposits: first input | Accepted | 2.04B | 2.75M | 0.3055 ADA |
| Merge 3 deposits: second, third input | Accepted | 15–17M | 30–34K | 0.0028, 0.0032 ADA |
| Tampered signature | Rejected | | | |
| Changed amount | Rejected | | | |
| Extra output | Rejected | | | |
| Added input | Rejected | | | |
| Another wallet's key | Rejected | | | |
| First wallet input without a signature | Rejected | | | |
| Deferring to another script's input | Rejected | | | |
| Not a spend | Rejected | | | |

The bare verifier costs 0.29–0.31 ADA on fresh signatures, so the wallet logic around it adds about 0.01 ADA.

## On preprod

The wallet made real spends on Cardano's preprod testnet on 9 December 2026. Each transaction was built with cardano-cli. Its intent was read back from the transaction body and signed, and the finished transaction went through the ledger's own script evaluator before it was submitted. [Koios](https://preprod.koios.rest) reports every script as valid.

| Spend | Transaction | Fee | Execution used |
|---|---|---|---|
| Pay 10 tADA, change back to the same address | [e7479a15…](https://preprod.cardanoscan.io/transaction/e7479a15ac3ce0909e20a063294439ef6f92340f82a9f081b9121f236c853b57) | 885,808 | 297,185 (1.98B CPU, 2.68M memory) |
| Merge that change with a second deposit: the same key signs again | [d30b7c7a…](https://preprod.cardanoscan.io/transaction/d30b7c7ae2120e3786727b4a92a5f21a1ffb84b58a13a038b7393e951b42a774) | 893,023 | 309,691, plus 2,786 for the input that defers |

Amounts in lovelace. A second, independent run with its own key and tooling landed too: a payment from two deposits ([ccfc8d5d…](https://preprod.cardanoscan.io/transaction/ccfc8d5d6a6a68399fd60e5a97f6c81c51263c4cb4ed042eaa99385af09edaf3), 899,732) and a second spend from the same address ([71872c8f…](https://preprod.cardanoscan.io/transaction/71872c8f3027210188834565030f3d8c484c0de9a17fe3b8e4d0900083c88a01), 889,065).

Where the payment's fee went:

| Part | Lovelace |
|---|---|
| Size: 155,381 + 44 × 8,515 bytes | 530,041 |
| Execution, at the declared budget (6% over what it used) | 314,937 |
| Reference script: 15 × 2,722 bytes | 40,830 |
| **Total** | **885,808** |

The check's cost depends on the message signed: 1.98B to 2.08B CPU across these spends, against 2.03B on the judge. The signature takes about half of the 16 KB maximum transaction size. Each wallet deploys its own reference script once, a refundable deposit of roughly 13 ADA, or includes it in every spend.

Wallet script `8fb260ac8c6363764c9a2438926396b852115caea40fae05957f8c4d`, at `addr_test1wz8myc9v333kxajvngjr3ynrj6u9yy2u46jqlts9j4lccnggd0and`. The harness and a full record of the run are in [post-quantum-cardano/preprod](https://github.com/cardanobikes/post-quantum-cardano/tree/main/preprod).

## v2: one post-quantum key for spending, stake and DRep

`onchain/slh_dsa_wallet_v2.uplc` is the same wallet, extended so that the post-quantum key also controls delegation, rewards and governance. Every action ran on preprod (below).

- **One script for every credential.** The script hash is the wallet's payment credential, its stake credential and its DRep credential. The script runs for spending, rewarding (withdrawals), certifying (stake registration, delegation, DRep registration and retirement) and voting. It refuses minting and proposing. An address with the script as both payment and stake credential has no Ed25519 key behind it.
- **A wider signed message:**

  `blake2b_256("cardanochest/slh-dsa-wallet/v2" ‖ serialiseData([input refs, outputs, fee, mint, certificates, withdrawals, validity range, votes, proposals, treasury donation]))`

  This is a Plutus Data list of those TxInfo fields, in TxInfo order. Certificates, withdrawals and votes are covered, so nobody can swap the pool, the DRep or the vote. The fee and the validity range are covered too (see [What the signature doesn't cover](#what-the-signature-doesnt-cover)).
- **Still one signature check per transaction.**
  - If the transaction spends from the wallet, the wallet's first input checks the signature.
  - Otherwise the check runs on the first entry in the transaction's redeemers whose credential is the wallet's: a certificate, a withdrawal or a vote.
  - Every other run of the script finds the same entry and defers to it, for 6.8–13.2M CPU.
- **Bootstrap.** Registering the script stake credential ran the script as well. Conway's registration certificate carries the deposit and needs a witness, so the wallet's own signature is all it takes to start.
- **The budget is declared before signing.** The fee is signed, and the fee depends on the declared execution budget. Over 40 signatures the check took 1.89–2.13B CPU and 2.62–2.83M memory, so v2 declares 2.2B and 2.9M. If a signature doesn't fit, it's redone with the fee 1 lovelace higher, which changes the message; none of the runs below needed that. On preprod the declared budget came to 13,600–33,400 lovelace more than the checks used. v1 avoids that by tightening its budget after signing.

### v2 on preprod

On 9 December 2026, one key registered the wallet's stake credential, delegated it, registered the wallet as a DRep, delegated the wallet's votes to it, withdrew, voted, then retired the DRep and deregistered while spending from the wallet. Fees and deposits were paid by a separate funding key, except in the last transaction, which the wallet paid itself. [Koios](https://preprod.koios.rest) reports every script as valid.

| Transaction | Run that checks the signature | Block | Fee | Execution used |
|---|---|---|---|---|
| Register the stake credential, delegate to a pool | Certificate 0 | 5,510,165 | 909,180 | 2.04B CPU, 2.75M memory (305,716); certificate 1 defers (2,779) |
| Register as a DRep, delegate the wallet's votes to it | Certificate 0 | 5,510,167 | 909,312 | 1.94B, 2.65M (292,547); certificate 1 defers (2,779) |
| Withdraw 0 | Withdrawal | 5,510,169 | 901,269 | 2.09B, 2.80M (312,324) |
| Vote Abstain on an InfoAction as the DRep | Vote | 5,510,170 | 903,029 | 2.00B, 2.71M (301,042) |
| Spend 100 tADA, retire the DRep, deregister (502 tADA of deposits back) | Wallet input | 5,510,171 | 912,558 | 2.05B, 2.75M (306,326); two certificates defer (1,558 each) |

Amounts in lovelace. All five carried a validity range ending at slot 141,172,628, inside the signed message.

Transactions:
- Register and delegate: [b4aad9b5…](https://preprod.cardanoscan.io/transaction/b4aad9b57dc35c9d9cf639f8e365b12f9c7a78c84585be67f549d6705167473b)
- DRep: [24330753…](https://preprod.cardanoscan.io/transaction/243307539f5c53db261644121fa100e22fdebe64f1293337284b54ff4e2427ea)
- Withdraw: [1d1f36e7…](https://preprod.cardanoscan.io/transaction/1d1f36e78eb0af32c3108a4d87edd0a5b999d338dd7fce4ce0a884908285b52b)
- Vote: [c15c7f34…](https://preprod.cardanoscan.io/transaction/c15c7f34a7397fefbec1abb04bfae8ecbae8ed3dff78c2b31c95d036ff61e41e)
- Spend and deregister: [976b7f46…](https://preprod.cardanoscan.io/transaction/976b7f46ab24a968100c828d65133ae626ba504ba5d92adaed1027c2cd7cee43)
- Setup (reference script, 100 tADA to the wallet; funding key): [8fe3310f…](https://preprod.cardanoscan.io/transaction/8fe3310f72c905d0f84cdf46ee5cc0d8d12d1628b84e6042de549d8cff5795b4)

Where the withdrawal's fee went:

| Part | Lovelace |
|---|---|
| Size: 155,381 + 44 × 8,522 bytes | 530,349 |
| Execution, at the declared 2.2B CPU and 2.9M memory | 325,950 |
| Reference script: 15 × 2,998 bytes | 44,970 |
| **Total** | **901,269** |

What the chain shows:
- **Stake and DRep.** The stake credential was registered and delegated, then deregistered. The DRep was registered, then retired. Both deposits came back, and afterwards the node shows neither the stake address nor the DRep.
- **The vote.** Koios records it (DRep `drep1y0wlxjqj2q86l6fspav4j830nk9f5vfklvegnhxp30gzh5qkdkq6j`, Abstain, block 5,510,170). After the DRep retired, the vote no longer appears in the proposal's vote map.
- **The withdrawal** came after the vote delegation, so the rule that withdrawals need a DRep delegation didn't come into play.
- **Ledger and judge agree.** The online evaluator's costs matched the offline ones exactly. The deferring runs cost the same on the ledger as on the judge.

The v2 script is `ddf34812500fafe9300f59591e2f9d8a9a3136fb3289dcc18bd02bd0` (2,998 bytes with its key). Its addresses:
- wallet: `addr_test1xrwlxjqj2q86l6fspav4j830nk9f5vfklvegnhxp30gzh5xa7dypy5q04l5nqr6ety0zl8v2ngcnd7ej38wvrz7s90gqs78uwe`
- stake: `stake_test17rwlxjqj2q86l6fspav4j830nk9f5vfklvegnhxp30gzh5qvkset8`

It uses the same SLH-DSA key as the v1 wallet; the domain tags keep their signatures apart. The pool was `pool1qp2xfc2eml6ut7xvy20rlvc7vwxej0a5c07emt4v3nr3xju7rw0`, and the InfoAction `gov_action1cpu6ve8p4qshvwg6rfjgp07qcmpw7pshczhspuunsv672l6fxtssqhntw0k`. The harness is `preprod/cw2.py` in [post-quantum-cardano](https://github.com/cardanobikes/post-quantum-cardano/tree/main/preprod).

### v2 tests

`tests/make_vectors_v2.py` builds 28 cases with the same two test keys and a Python model of the v2 validator. The judge agrees with the model on all 28.

| Case | Result | CPU |
|---|---|---|
| Pay with a validity range | Accepted | 2.01B |
| Pay: tampered signature, another key, a v1 signature, fee changed, validity range moved or dropped, a withdrawal added, a donation added | Rejected | |
| Register and delegate: certificate 0 checks | Accepted | 2.03B |
| Register and delegate: certificate 1 defers | Accepted | 13.2M |
| Register and delegate: no signature, pool changed | Rejected | |
| DRep registration and vote delegation: certificate 0 checks, certificate 1 defers | Accepted | 2.00B, 13.2M |
| DRep registration: tampered signature | Rejected | |
| Withdraw 0 | Accepted | 2.06B |
| Withdraw: amount changed | Rejected | |
| Vote | Accepted | 2.09B |
| Vote: changed to Yes, another key | Rejected | |
| Spend and deregister: the spend checks, the certificates defer (with or without a signature) | Accepted | 2.00B, 6.8M |
| Spend and deregister: the spend without a signature | Rejected | |
| Another script's spend and withdrawal in the same transaction | Accepted | 2.07B |
| Minting, proposing | Rejected | |

## v3: the BIKES wallet

v3 is v2 with the BIKES domain tag, `BIKES/slh-dsa-wallet/v3`. The logic, the costs and the rules are v2's; the script hash is new, and a v2 signature doesn't verify under v3 (test case `pay-v2-signature`). v1 and v2 stay as they are, so their preprod wallets and test vectors still check.

- **Signed message:** `blake2b_256("BIKES/slh-dsa-wallet/v3" ‖ serialiseData([input refs, outputs, fee, mint, certificates, withdrawals, validity range, votes, proposals, treasury donation]))`
- **Script:** `onchain/slh_dsa_wallet_v3.uplc`, generated by `onchain/gen_wallet_v3.py`.
- **Tests:** `tests/make_vectors_v3.py` builds v2's 28 cases plus `pay-v2-signature`, with the same deterministic TEST keys. The judge agrees with the model on all 29. A payment's checking run: 1.96B CPU, 2.67M memory, 0.296 ADA.

### v3 on preprod (10 December 2026)

The same cycle as v2, with a new key. [Koios](https://preprod.koios.rest) reports every script as valid.

| Transaction | Run that checks | Block | Fee | Execution used |
|---|---|---|---|---|
| Register the stake credential, delegate to a pool, register as a DRep, delegate the wallet's votes to it | Certificate 0 | 5,513,452 | 922,872 | 2.04B CPU, 2.73M memory (305,063); 3 runs defer (2,779) |
| Withdraw 0 and vote Abstain on an InfoAction as the DRep | Withdrawal | 5,513,456 | 908,899 | 2.12B CPU, 2.81M memory (315,176); 1 run defers (2,476) |
| Spend 100 tADA, retire the DRep, deregister (502 tADA of deposits back) | Wallet input | 5,513,459 | 912,453 | 2.00B CPU, 2.70M memory (300,318); 2 runs defer (1,558) |

Amounts in lovelace.

Transactions:
- Setup (reference script, 100 tADA to the wallet; funding key): [4398a0fb…](https://preprod.cardanoscan.io/transaction/4398a0fbed97c50152ce86b07accb8c0d60d3cae7a86612c6f2ca3d1d8c80124)
- Certificates: [936d489b…](https://preprod.cardanoscan.io/transaction/936d489beb32612ff5cc1998c144a8bddfb6e92cfd49180ccaa20a2254010a84)
- Withdraw and vote: [25d43a0b…](https://preprod.cardanoscan.io/transaction/25d43a0bbeb8340ab4826ae9162f62eb74b264494e8a7bb307b8c4374eeae9d2)
- Spend and deregister: [43712e77…](https://preprod.cardanoscan.io/transaction/43712e77dcc52002c01000716aee39df1888be1a3a0bb9ca96512ffa92be7848)

The v3 script is `91ededb06a855f3975133203409fd766b2bcce8b1213d581696b4e54` (2,991 bytes with its key). Wallet address `addr_test1xzg7mmdsd2z47wt4zveqxsyl6ant90xw3vfp84vpd945u4y3ahkmq659tuuh2yejqdqfl4mxk27vazcjz02cz6ttfe2qv8udjk`, stake address `stake_test17zg7mmdsd2z47wt4zveqxsyl6ant90xw3vfp84vpd945u4q3nfz06`. The harness is [post-quantum-cardano/preprod](https://github.com/cardanobikes/post-quantum-cardano/tree/main/preprod) (`cw3.py live-compact slh3`).

The [quantum canary's](https://github.com/cardanobikes/cardano-quantum-canary) v2 gate uses this v3 wallet for its post-quantum path: [849fca43…](https://preprod.cardanoscan.io/transaction/849fca43f2c9e0280bb517a066097c034265fd4d887f20659316e0882a6e9353) spent the gate and a v3 wallet UTxO in one transaction (fee 930,303; the wallet's check 2.09B CPU, 2.80M memory).

Rebuild and check v3:

```
python3 onchain/gen_wallet_v3.py
```
```
python3 tests/make_vectors_v3.py
```
```
uplc-judge import onchain/slh_dsa_wallet_v3.uplc --out slh_dsa_wallet_v3.flat.hex
```
```
uplc-judge eval --program slh_dsa_wallet_v3.flat.hex --cases tests/cases_v3.json > tests/result_v3.json
```
```
python3 tests/score.py tests/result_v3.json tests/expected_v3.json
```

## v4: gated on the quantum canary

v4 is v3 with the domain tag `BIKES/slh-dsa-wallet/v4` and a second way to authorize a transaction: an Ed25519 path that works only while the [BIKES quantum canary](https://github.com/cardanobikes/cardano-quantum-canary) is unclaimed. The SLH-DSA path is v3's and always works.

- **Parameters:** the SLH-DSA key (as before), then the canary's token policy and an owner key hash, each as Data bytes: `wallet_v4(pk)(canary)(owner)(ctx)`.
- **The checking run's redeemer picks the path:**
  - bytes: a FIPS 205 signature over the v4 intent, as in v3;
  - a constructor (`Classic` = `Constr 0 []`): the owner's key hash is among the required signers, so the ledger checks the owner's Ed25519 signature over the whole transaction body, and a reference input holds exactly one canary token (empty name);
  - anything else fails.
- **Why it closes:** the canary's token exists only while nobody has broken the canary's secp256k1 key. Claiming the canary burns it, so no reference input can show it any more, and only the SLH-DSA path is left.
- **The trade-off:** someone who breaks Ed25519 without claiming the canary can use the `Classic` path. The canary catches only a breaker who would rather claim it (see its README).
- **Other runs** (other wallet inputs, certificates, withdrawals, votes) defer to the checking run as in v3. So `Classic` also covers staking and governance, whether the checking run is a spend or a certificate, withdrawal or vote.
- **Script:** `onchain/slh_dsa_wallet_v4.uplc`, generated by `onchain/gen_wallet_v4.py` (3,240 bytes before the parameters, v3 2,949). v1 to v3 generate the same bytes as before.
- **Tests:** `tests/make_vectors_v4.py` builds 46 cases with the same deterministic TEST keys: v3's 29 re-signed under the v4 tag, plus:
  - `pay-v3-signature`;
  - 15 for the `Classic` path: accepted with the canary and the owner, also for a certificate, a withdrawal and with other signers and reference inputs; refused without the canary, with another policy's token, a quantity of 2, another token name, without the owner, and with an integer, a list or empty bytes as the redeemer;
  - an SLH-DSA spend with the canary shown, which the signature still decides.
  
  The judge agrees with the model on all 46.

| Check (judge) | CPU | Memory | Execution |
|---|---|---|---|
| SLH-DSA payment, checking run | 1.98B | 2.68M | 297,149 |
| `Classic` payment, checking run | 25M | 52K | 4,782 |
| `Classic`, another wallet input | 14M | 30K | 2,777 |

### v4 on preprod (11 December 2026)

A new SLH-DSA key, the canary v2's policy (`742cfbac…`, the real canary, unclaimed) and the funding key's hash as owner. Script `0ef65e61d6b1ca46082ea4328115c79963ea7d4c183b25d6f9df5355` (3,348 bytes with its parameters), wallet address `addr_test1xq80vhnp66cu53sg96jr9qg4c7vk86nafsvrkfwkl804x4gw7e0xr443efrqst4yx2q3t3uev0486nqc8vjad7wl2d2s4rs0nw`. Every transaction was run through the node's evaluator before it was signed.

| Transaction | Path | Fee | Execution used |
|---|---|---|---|
| Setup: reference script, 100 tADA to the wallet (no script runs) | none | 321,129 | |
| Pay 10 tADA, the canary UTxO as a reference input and the owner as a required signer | `Classic` | 243,472 | 25M CPU, 52K memory (4,782) |
| Pay 10 tADA from the change | SLH-DSA | 909,797 | 2.00B CPU, 2.70M memory (299,912) |

Amounts in lovelace. Transactions: setup [1e54c949…](https://preprod.cardanoscan.io/transaction/1e54c9497abcc04753d9439eead6802a0d22fd1dafe31dae7a0b50009f39804d), `Classic` [41366fd6…](https://preprod.cardanoscan.io/transaction/41366fd6b64181d9700de2fc35244ffd0fa3e40607ca6cee29051867ea4e6e6b), SLH-DSA [bcfd046b…](https://preprod.cardanoscan.io/transaction/bcfd046b3f7bdc08a952d236c4d9070b9c2af343d6116f35c281ddee8dd64d64).

The node's evaluator refused two `Classic` spends of the remaining UTxO and nothing was submitted: one without the canary reference input, one without the owner as a required signer. The same transaction with both built, as a control. The harness is `slh4run.py` in [post-quantum-cardano/preprod](https://github.com/cardanobikes/post-quantum-cardano/tree/main/preprod), signing with this repo's `signer/` built as a static binary. The record is `2026-12-11-slh4.json` there.

## What the signature doesn't cover

Scripts can't see collateral, metadata or the witness set. They also can't sign the transaction id, because the body commits to the redeemer.

**v1** signs input references and outputs only. Until a spend is confirmed, anyone who sees it can rebuild it under another transaction id, with their own collateral, another validity interval or added metadata, and the script still accepts it. This was shown on preprod for this wallet and for [cardano-pq-vault](https://github.com/cardanobikes/cardano-pq-vault), which has operating rule 7 about it. The funds still go only where the outputs say. But:
- the transaction id isn't fixed until the spend is confirmed;
- a signed spend doesn't expire: a TTL the signer chose can be dropped;
- metadata isn't covered;
- a transaction built on an unconfirmed parent must be signed again if the parent lands under another id.

**v2** also signs the fee and the validity range. Ledger dry runs, rebuilding a signed withdrawal around the same signature:

| Change | Result |
|---|---|
| Validity range moved or dropped | Script fails |
| Fee raised or lowered by 1,000 lovelace | Script fails |
| Other collateral | Script passes: a valid transaction with another id |
| Metadata added | Script passes, but the signed fee is now under the minimum: rejected |

So a v2 signer's validity range is binding, and a signed spend can expire. At the minimum fee there's no room left for added metadata or a treasury donation. The transaction id still isn't fixed: another collateral input gives a valid transaction with another id. So a transaction built on an unconfirmed parent can still die and need signing again.

The same on preprod, with a second key as the re-wrapper, supplying its own collateral:

| Test | Transaction | Result |
|---|---|---|
| A pending v2 spend, rebuilt with the re-wrapper's collateral | [c1cf76a4…](https://preprod.cardanoscan.io/transaction/c1cf76a4e11cd26b280fd7ff2d1e9b8580d2a002cdfc9a87ccecbe02f65de7ec) | Confirmed in block 5,510,202 under another id, script valid. The owner's own transaction (77ca2a9d…) was then refused: "All inputs are spent" |
| A v2 spend signed with a validity range that had already ended | d97b38c4… | Refused by the node: `OutsideValidityIntervalUTxO` |
| The same, rebuilt without a validity range | ffeba8b2… | Refused: the script failed |
| The same, rebuilt with a later validity range | 8ac76a69… | Refused: the script failed |

With the v1 message shape, an expired spend revived this way confirmed (cardano-pq-vault's test, block 5,510,070). The wallet's funds then went home in one v2 merge of two inputs, [d9020d7f…](https://preprod.cardanoscan.io/transaction/d9020d7f50ad3b792a761b3b00f1dbe1bf0e779a6148d2c749e17a4189454604), block 5,510,203, fee 905,836. The first input checked (2.00B CPU, 2.71M memory); the second deferred (14.2M, 29.6K).

## Choosing between the post-quantum wallets

| | [cardano-pq-vault](https://github.com/cardanobikes/cardano-pq-vault) (WOTS+C) | [cardano-falcon-wallet](https://github.com/cardanobikes/cardano-falcon-wallet) (Falcon-512) | **cardano-slh-dsa-wallet** (SLH-DSA) |
|---|---|---|---|
| Standard | WOTS+C, no NIST standard | FIPS 206 draft; cheaper variant uses ETHFALCON's hash | **FIPS 205, final** |
| Security rests on | Hash functions | Lattices | **Hash functions** |
| Key use | One signature per key | Many | Many |
| Signer state | Must never reuse a key | Stateless | **Stateless** |
| Address | New address every spend | One, reused | One, reused |
| Staking | Not possible | Any stake credential; v2 is its own stake and DRep credential | Any stake credential; v2 is its own stake and DRep credential |
| Execution per spend | 0.087 ADA | 0.566 ADA | 0.303 ADA |
| Signature | 2,080 bytes | 2,600 bytes (packed) | 7,856 bytes |
| Whole spend on preprod | 0.38–0.39 ADA | 0.94 ADA | 0.89 ADA |

## Limits

- **The verifier** is cardanobikes' improve.blue submission. It was audited separately: hash inputs against an independent FIPS 205 verifier in Python, the 6 official vectors (NIST ACVP and CIP-0206) and mutation testing, with no bugs found. That audit covered the verifier, not this wallet around it.
- **Classical parts.** The collateral input and its Ed25519 witness are classical, but collateral is only taken if the script fails. A classical stake key on the address could have its rewards withdrawn by a quantum attacker; use none, or v2, which is its own stake credential.
- **Transaction size.** At about 8.7 KB, a spend leaves less room than usual for other scripts and outputs in the same transaction.
- **Governance (v2).** A post-quantum DRep key protects that DRep's votes; delegators' own stake keys still decide where voting power points.
- **v2 refuses minting and proposing,** and every action, a vote included, is one transaction of about 8.5 KB and 0.9 ADA.
- **What the signature doesn't cover:** the transaction id, collateral and metadata, and in v1 also the fee and validity range. See [What the signature doesn't cover](#what-the-signature-doesnt-cover).
- **Not audited** as a wallet. It has run on preprod (above), not on mainnet.

## Reproduce

Rust (stable), Python 3, Aiken v1.1.21 (only to re-derive the verifier's text), and `uplc-judge` from https://github.com/Ryun1/improve.blue (`challenges/plutus-slh-dsa/judge`).

```
cargo build --release --manifest-path signer/Cargo.toml
```
```
python3 onchain/gen_wallet.py
```
```
python3 tests/check_builder.py
```
```
python3 tests/make_vectors.py
```
```
uplc-judge import onchain/slh_dsa_wallet.uplc --out slh_dsa_wallet.flat.hex
```
```
uplc-judge eval --program slh_dsa_wallet.flat.hex --cases tests/cases.json > tests/result.json
```
```
python3 tests/score.py tests/result.json tests/expected.json
```

v2:

```
python3 onchain/gen_wallet_v2.py
```
```
python3 tests/make_vectors_v2.py
```
```
uplc-judge import onchain/slh_dsa_wallet_v2.uplc --out slh_dsa_wallet_v2.flat.hex
```
```
uplc-judge eval --program slh_dsa_wallet_v2.flat.hex --cases tests/cases_v2.json > tests/result_v2.json
```
```
python3 tests/score.py tests/result_v2.json tests/expected_v2.json
```

`onchain/slh_dsa_verify.uplc` is the submission's `program.flat.hex` decoded with `aiken uplc decode --hex` and put on one line; it re-encodes to the submission's exact 2,371 bytes. The cases pass the wallet's key first, then the ScriptContext.

## Layout

- `onchain/gen_wallet_v3.py`, `onchain/slh_dsa_wallet_v3.uplc`, `tests/make_vectors_v3.py`, `tests/*_v3.json`: v3, the BIKES wallet.
- `onchain/gen_wallet_v4.py`, `onchain/slh_dsa_wallet_v4.uplc`, `.flat.hex`, `tests/make_vectors_v4.py`, `tests/*_v4.json`: v4, gated on the quantum canary.
- `onchain/gen_wallet.py`: generates the validator around the verifier.
- `onchain/slh_dsa_verify.flat.hex`, `.uplc`: the verifier from the plutus-slh-dsa submission.
- `onchain/slh_dsa_wallet.uplc`, `.flat.hex`: the generated validator, unapplied.
- `onchain/gen_wallet_v2.py`, `onchain/slh_dsa_wallet_v2.uplc`, `.flat.hex`: v2, the same for spending, stake and DRep.
- `offchain/pdata.py`, `offchain/context.py`: Plutus Data codec, the signed message, and ScriptContext building.
- `signer/`: FIPS 205 test signer and verifier (RustCrypto `slh-dsa` 0.2.0).
- `tests/`: vector generation, the builder check, cases, expected results and judge output (`*_v2` for v2).

## Credits and sources

- **NIST**, FIPS 205 (SLH-DSA), and the **SPHINCS+ team** (Aumasson, Bernstein, Beullens, Dobraunig, Eichlseder, Fluhrer, Gazdag, Hülsing, Kampanakis, Kölbl, Lange, Lauridsen, Mendel, Niederhagen, Rechberger, Rijneveld, Schwabe, Westerbaan).
- **Ryun1 / improve.blue:** the plutus-slh-dsa challenge, its baseline and judge harness, and the `uplc-judge` with its pinned cost model. The verifier submission builds on Ryun1's `ryun1-try-20261206`: https://github.com/Ryun1/improve.blue
- **RustCrypto** `slh-dsa`: the signer used for the test vectors.
- **IntersectMBO** `plutus-ledger-api`: the Plutus V3 ScriptContext, certificate and voter encodings v2 reads.
- **HarmonicLabs/winternitz-vault:** the first Winternitz vault on Cardano. It signs the serialised inputs and outputs instead of the transaction id, the approach this repository also takes: https://github.com/HarmonicLabs/winternitz-vault
- **Signed intents and domain separation:** the Cardano Developer Portal's guidance on signature domain separation.
- **IntersectMBO** cardano-node and cardano-cli, **IOG**'s Mithril (which bootstrapped the preprod node) and **Koios** (an independent check that the preprod transactions landed with valid scripts, and the record of v2's vote).
- **This repository:** cardanobikes (BIKES stake pool), author. Research, code and measurements were done with Claude (Anthropic) as an AI assistant.

## License

Apache-2.0.
