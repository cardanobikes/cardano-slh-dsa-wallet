//! slh-signer sign <label>   reads message hex lines on stdin; prints the public key, then one signature per line
//! slh-signer verify         reads "pk msg sig" hex triples per line; prints true or false per line
//! Keys are deterministic TEST keys derived from the label. Never use them for funds.
use sha2::{Digest, Sha256};
use slh_dsa::{Sha2_128s, Signature, SigningKey, VerifyingKey};
use std::io::{self, BufRead, Write};

const N: usize = 16;

fn seed(label: &str, part: &str) -> [u8; N] {
    let h = Sha256::digest(format!("cardano-slh-dsa-wallet test key {label} {part}").as_bytes());
    h[..N].try_into().unwrap()
}

fn verify(pk: &[u8], msg: &[u8], sig: &[u8]) -> bool {
    let Ok(vk) = VerifyingKey::<Sha2_128s>::try_from(pk) else { return false };
    let Ok(s) = Signature::<Sha2_128s>::try_from(sig) else { return false };
    vk.try_verify_with_context(msg, &[], &s).is_ok()
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let stdin = io::stdin();
    let mut out = io::stdout().lock();
    match args.get(1).map(String::as_str) {
        Some("sign") => {
            let label = args.get(2).expect("label");
            let sk = SigningKey::<Sha2_128s>::slh_keygen_internal(
                &seed(label, "sk_seed"),
                &seed(label, "sk_prf"),
                &seed(label, "pk_seed"),
            );
            let vk: &VerifyingKey<Sha2_128s> = sk.as_ref();
            let pk = vk.to_vec();
            writeln!(out, "{}", hex::encode(&pk)).unwrap();
            for line in stdin.lock().lines() {
                let msg = hex::decode(line.unwrap().trim()).expect("message hex");
                let sig = sk.try_sign_with_context(&msg, &[], None).expect("empty context").to_vec();
                assert_eq!(sig.len(), 7856);
                assert!(verify(&pk, &msg, &sig), "signature verifies");
                writeln!(out, "{}", hex::encode(&sig)).unwrap();
            }
        }
        Some("verify") => {
            for line in stdin.lock().lines() {
                let line = line.unwrap();
                let parts: Vec<Vec<u8>> = line.split_whitespace().map(|p| hex::decode(p).expect("hex")).collect();
                let part = |i: usize| parts.get(i).cloned().unwrap_or_default();
                writeln!(out, "{}", verify(&part(0), &part(1), &part(2))).unwrap();
            }
        }
        _ => panic!("usage: slh-signer sign <label> | verify"),
    }
}
