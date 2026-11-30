//! Public RFC 8032 test vector, not a wallet or production secret.
use acp_crypto::ed25519::Ed25519SecretKey;
use ed25519_dalek::{Signature, VerifyingKey};

#[test]
fn rfc8032_seed_public_key_and_signature_remain_compatible() {
    let seed: [u8; 32] = hex::decode("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60").unwrap().try_into().unwrap();
    let expected: [u8; 32] = hex::decode("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a").unwrap().try_into().unwrap();
    assert_eq!(Ed25519SecretKey::from_seed(seed).public_key().0, expected);
    let signature: [u8; 64] = hex::decode(concat!(
        "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155",
        "5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"
    )).unwrap().try_into().unwrap();
    VerifyingKey::from_bytes(&expected).unwrap().verify_strict(b"", &Signature::from_bytes(&signature)).unwrap();
}
