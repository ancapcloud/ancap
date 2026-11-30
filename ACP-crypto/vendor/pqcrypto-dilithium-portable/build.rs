//! Build only the unchanged upstream portable legacy Dilithium implementation.
use std::{env, path::Path};

fn main() {
    assert!(env::var_os("CARGO_FEATURE_AVX2").is_none()
        && env::var_os("CARGO_FEATURE_NEON").is_none(),
        "ANCAP legacy Dilithium fork supports portable CLEAN verification only");
    println!("cargo:rustc-check-cfg=cfg(enable_x86_avx2)");
    println!("cargo:rustc-check-cfg=cfg(enable_aarch64_neon)");
    let includes = env::var("DEP_PQCRYPTO_INTERNALS_INCLUDEPATH").unwrap();
    for variant in ["dilithium2", "dilithium3", "dilithium5"] {
        let directory = Path::new("pqclean/crypto_sign").join(variant).join("clean");
        let mut builder = cc::Build::new();
        if env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("wasi") {
            builder.flag(format!("--sysroot={}", env::var("WASI_SDK_DIR").expect("WASI_SDK_DIR")));
        }
        builder.include(&includes).include("pqclean/common").include(&directory);
        for file in glob::glob(directory.join("*.c").to_str().unwrap()).unwrap() {
            builder.file(file.unwrap());
        }
        builder.compile(&format!("{variant}_clean"));
    }
}
