from pathlib import Path


def test_dockerfiles_keep_rebuild_caches_out_of_the_image():
    api = Path("Dockerfile").read_text(encoding="utf-8")
    frontend = Path("frontend-app/Dockerfile").read_text(encoding="utf-8")

    assert "type=cache,target=/usr/local/cargo/registry" in api
    assert "type=cache,target=/app/ACP-crypto/target" in api
    assert "cp ACP-crypto/target/release/walletd /out/walletd" in api
    assert "COPY --from=wallet-builder /out/walletd /usr/local/bin/walletd" in api
    assert "type=cache,target=/root/.cache/pip" in api
    assert "type=cache,target=/root/.npm" in frontend
    assert "type=cache,target=/app/.next/cache" in frontend


def test_ci_reuses_dependency_and_compiler_caches():
    backend = Path(".github/workflows/backend-ci.yml").read_text(encoding="utf-8")
    frontend = Path(".github/workflows/frontend-ci.yml").read_text(encoding="utf-8")

    assert backend.count("cache: pip") == 2
    assert "docker/setup-buildx-action@f87e5991a6d7451dcb8d9637bfbc97413f497069" in backend
    assert "--cache-to type=gha,mode=max,scope=ancap-api" in backend
    assert "path: frontend-app/.next/cache" in frontend
    assert "path: ~/.cache/ms-playwright" in frontend
    assert "scope=ancap-api" in frontend
