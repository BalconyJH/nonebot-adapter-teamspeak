# nonebot-adapter-teamspeak

让 NoneBot2 以普通客户端身份收发 TeamSpeak 频道文字和私聊。无需 ServerQuery 账号。已验证 TS3 Server 3.13.8、3.13.9 和 TS6 Server 6.0.0-beta15。

[快速开始](docs/index.md) · [配置与兼容性](docs/configuration.md) · [插件接口](docs/api.md)

## Docker 部署

已有 TeamSpeak 容器时，在 `.env` 中按 [.env.docker.example](.env.docker.example) 设置现有 Docker 网络名和 TeamSpeak 服务名。使用容器内的 UDP 端口，设置 `"direct":true`。

```sh
docker compose -f compose.yaml -f compose.network.yaml up -d --build
```

连接宿主机或远端服务器时使用 `docker compose up -d --build`。地址选择、网络别名和身份卷见[本机和 Docker 互联](docs/configuration.md#本机和-docker-互联)。

## 本地开发

源码构建需要 Python 3.12+、uv 和稳定版 Rust。运行示例前，将 `.env.example` 复制为 `.env` 并设置服务器地址。

```sh
uv run --locked python examples/bot.py
uv run --locked pytest -q
uv run --locked --only-group docs zensical serve
```

默认测试离线运行。仅在自有空频道中设置 `TS_TEST_ADDRESS` 和 `TS_TEST_CHANNEL`，运行 `uv run --locked pytest tests/test_live.py`。测试会登录两个客户端并实际发送消息。可选变量为 `TS_TEST_VERSION`、`TS_TEST_PASSWORD` 和 `TS_TEST_CHANNEL_PASSWORD`。

## 持续集成

[CI](.github/workflows/ci.yml) 按顺序执行静态检查、Rust 测试、pytest 与 NoneBug、Noneload、可选的真机测试、源码包及 Wheel 构建，最后验证 Docker 容器间的 UDP 收发及 Bot 握手。任一阶段失败会阻止后续阶段，同一矩阵中尚未完成的任务会被取消。分支保护可要求 `CI Pass` 通过。

- 静态检查在 Python 3.12 上运行，使用 `uv sync --locked --no-install-project` 跳过原生扩展构建。pytest 与 Noneload 覆盖 Python 3.12、3.13 和 3.14。
- 手动运行 CI 并勾选 `live` 后，分别使用 GitHub Environments `ts3` 和 `ts6`。各环境设置 Secret `TS_TEST_ADDRESS`，变量 `TS_TEST_CHANNEL` 和 `TS_TEST_VERSION`（完整版本号，例如 `3.13.9` 或 `6.0.0-beta15`）。需要密码时添加 Secrets `TS_TEST_PASSWORD` 和 `TS_TEST_CHANNEL_PASSWORD`。请使用独立空频道，测试会登录两个客户端并发送消息。
- 每个平台从同一份 sdist 构建 Python 3.12+ 的 ABI3 Wheel，并在隔离环境中导入原生模块。支持 Linux x86_64 和 ARM64、Windows x64、macOS Intel 和 Apple Silicon。
- 默认分支推送通过 CI 后部署文档。仓库的 Pages 发布源需要设为 GitHub Actions。
- 推送与项目版本一致的标签（例如 `v0.1.0`）会在 CI 通过后发布到 PyPI，再创建 GitHub Release。请先配置 PyPI Trusted Publishing、GitHub 环境 `pypi` 和发布标签保护。发布任务复用本次 CI 验证过的构建产物。
- [依赖审计](.github/workflows/audit.yml) 每周一运行，也可手动触发。Dependabot 每周检查 uv、Cargo 和 GitHub Actions 更新。
