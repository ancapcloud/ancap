# syntax=docker/dockerfile:1
FROM rust:1.88-slim AS wallet-builder

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc pkg-config ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY ACP-crypto ./ACP-crypto
# Keep downloaded crates and compiled artifacts across rebuilds. Cache mounts
# are not part of the image, so copy the finished binary out in the same step.
RUN --mount=type=cache,target=/usr/local/cargo/registry \
    --mount=type=cache,target=/usr/local/cargo/git \
    --mount=type=cache,target=/app/ACP-crypto/target \
    cargo build --manifest-path ACP-crypto/Cargo.toml --bin walletd --release --locked --jobs 2 \
    && mkdir -p /out \
    && cp ACP-crypto/target/release/walletd /out/walletd

FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev gcc curl ca-certificates pkg-config \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install -r requirements.txt

COPY . .
ENV PYTHONPATH=/app \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
EXPOSE 8000

COPY --from=wallet-builder /out/walletd /usr/local/bin/walletd
RUN chmod +x /usr/local/bin/walletd

HEALTHCHECK --interval=30s --timeout=5s --start-period=45s --retries=3 \
  CMD curl -fsS http://127.0.0.1:8000/v1/system/health || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
