//! Generate Nostr keypairs and NIP-OA owner attestation tags for new agents.
//!
//! Usage:
//!   cargo run -p buzz-sdk --example gen_agent_keys -- <owner_nsec_or_hex> <count>

use buzz_sdk::nip_oa;
use nostr::{Keys, ToBech32};

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.len() < 3 {
        eprintln!("Usage: {} <owner_nsec_or_hex> <count>", args[0]);
        std::process::exit(1);
    }

    let owner_keys = Keys::parse(&args[1]).expect("invalid owner key");
    let count: usize = args[2].parse().expect("invalid count");

    let mut out = Vec::with_capacity(count);
    for _ in 0..count {
        let agent_keys = Keys::generate();
        let pubkey_hex = agent_keys.public_key().to_hex();
        let nsec = agent_keys
            .secret_key()
            .to_bech32()
            .expect("failed to encode nsec");
        let auth_tag = nip_oa::compute_auth_tag(&owner_keys, &agent_keys.public_key(), "")
            .expect("failed to compute auth_tag");
        nip_oa::verify_auth_tag(&auth_tag, &agent_keys.public_key())
            .expect("self-verification of auth_tag failed");

        out.push(serde_json::json!({
            "pubkey": pubkey_hex,
            "private_key_nsec": nsec,
            "auth_tag": auth_tag,
        }));
    }

    println!("{}", serde_json::to_string_pretty(&out).unwrap());
}
