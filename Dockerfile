FROM rust:1-bookworm AS rust
FROM python:3.12-bookworm AS build
COPY --from=rust /usr/local/cargo /usr/local/cargo
COPY --from=rust /usr/local/rustup /usr/local/rustup
COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /usr/local/bin/uv
ENV RUSTUP_HOME=/usr/local/rustup CARGO_HOME=/usr/local/cargo PATH="/usr/local/cargo/bin:$PATH"
WORKDIR /app
COPY Cargo.toml Cargo.lock MANIFEST.in README.md pyproject.toml uv.lock .python-version ./
COPY src/ src/
COPY nonebot/ nonebot/
RUN uv sync --locked --no-dev --no-editable --no-python-downloads

FROM python:3.12-slim-bookworm
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DRIVER=~none LOCALSTORE_DATA_DIR=/app/.teamspeak
RUN useradd --uid 10001 --create-home bot && install -d -m 700 -o bot -g bot /app/.teamspeak
COPY --from=build /app/.venv /app/.venv
COPY examples/bot.py examples/bot.py
USER bot
VOLUME ["/app/.teamspeak"]
CMD ["python", "examples/bot.py"]
