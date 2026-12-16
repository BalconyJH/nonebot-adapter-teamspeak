FROM rust:1-bookworm AS rust
FROM python:3.12-bookworm AS build
COPY --from=rust /usr/local/cargo /usr/local/cargo
COPY --from=rust /usr/local/rustup /usr/local/rustup
COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /usr/local/bin/uv
ENV RUSTUP_HOME=/usr/local/rustup CARGO_HOME=/usr/local/cargo PATH="/usr/local/cargo/bin:$PATH"
WORKDIR /app
# Keep native compilation independent of Python source and packaging metadata.
ENV PYO3_BUILD_EXTENSION_MODULE=1 PYO3_PYTHON=/usr/local/bin/python3.12 CARGO_TARGET_DIR=/app/target
COPY Cargo.toml Cargo.lock ./
COPY src/ src/
RUN cargo build --release --locked

COPY pyproject.toml uv.lock .python-version ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project --no-python-downloads --link-mode=copy
COPY MANIFEST.in README.md ./
COPY nonebot/ nonebot/
# uv cache keys for editable development omit Python sources. Rebuild this package only.
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable --no-python-downloads --link-mode=copy \
        --refresh-package nonebot-adapter-teamspeak

FROM python:3.12-slim-bookworm
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DRIVER=~none LOCALSTORE_DATA_DIR=/app/.teamspeak
RUN useradd --uid 10001 --create-home bot && install -d -m 700 -o bot -g bot /app/.teamspeak
COPY --from=build /app/.venv /app/.venv
COPY examples/bot.py examples/bot.py
USER bot
VOLUME ["/app/.teamspeak"]
CMD ["python", "examples/bot.py"]
