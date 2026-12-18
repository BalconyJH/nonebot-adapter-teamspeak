# 仓库开发指南

本文档是 `nonebot-adapter-teamspeak` 的单一事实来源，面向人类贡献者与编码代理，约定目录结构、开发与检查命令、测试约束、Python/Rust 边界、NoneBot2 适配器规范以及发版流程。调整仓库结构、工作流或公共契约时，应同步更新本文档；在提交或交付变更前，先运行对应的静态检查与测试。

用户向的安装、配置与 API 文档见 [README.md](README.md) 与 [docs/](docs/)。

## 目录结构

| 路径 | 职责 |
| --- | --- |
| `nonebot/adapters/teamspeak/` | NoneBot2 适配器 Python 包本体（带 `py.typed` 与 `_native.pyi` 存根）。 |
| `nonebot/adapters/teamspeak/adapter.py` | 适配器生命周期、连接重连、AnyIO 事件分发任务组与 `_call_api` 路由。 |
| `nonebot/adapters/teamspeak/bot.py` | `Bot` 会话对象、具名 API、`call_api` 类型重载与 `handle_event` 前缀预处理。 |
| `nonebot/adapters/teamspeak/config.py` | Pydantic 配置模型、地址解析、直连 DNS 解析与 Localstore/旧版身份加载。 |
| `nonebot/adapters/teamspeak/event.py` | `Event`、`MessageEvent`、`ChannelMessageEvent`、`PrivateMessageEvent` 与事件构造。 |
| `nonebot/adapters/teamspeak/exception.py` | 继承自 `nonebot.exception` 的适配器专属异常体系。 |
| `nonebot/adapters/teamspeak/message.py` | `Message`、`MessageSegment` 与 `Text` 消息段子类。 |
| `nonebot/adapters/teamspeak/query.py` | TeamSpeak 命令编码/解码与隔离的 SSH / Raw TCP ServerQuery 会话。 |
| `nonebot/adapters/teamspeak/types.py` | 公共与内部共享类型别名（`Content`、`Params`、`Rows` 及参数 `TypedDict`）。 |
| `nonebot/adapters/teamspeak/utils.py` | 通过 `logger_wrapper("TeamSpeak")` 封装的适配器日志工具。 |
| `nonebot/adapters/teamspeak/_native.pyi` | Rust PyO3 扩展模块 `_native` 的静态类型存根，必须与 `src/lib.rs` 保持一致。 |
| `src/lib.rs` | PyO3 原生扩展（`abi3-py312`），封装 `tsclient-rs` UDP 客户端会话与转义函数。 |
| `tests/` | 单元测试、类型契约测试（`test_typing.py`）与可选实机集成测试（`test_live.py`）。 |
| `docs/`、`zensical.toml` | 中文用户文档与 Zensical 站点配置，推送 `main` 时由 CI 构建并部署至 GitHub Pages。 |
| `examples/bot.py`、`Dockerfile`、`compose*.yaml` | 最小可运行示例与容器化部署配置。 |
| `.github/` | CI 变更路由（`ci-plan.sh`）、多平台 Wheel 构建、覆盖率上传、PyPI 发布与集成测试工作流。 |

## 开发与检查工作流

仓库要求 Python `>=3.12`、[`uv`](https://docs.astral.sh/uv/) 与 Rust 工具链。常用验证命令如下：

```sh
# 同步开发依赖（不含本地构建时可加 --no-install-project）
uv sync --locked

# Python 静态检查与格式化（与 CI static 任务一致）
uv run --no-sync ruff check
uv run --no-sync ruff format --check
uv run --no-sync ty check
uv run --no-sync pyrefly check

# Rust 格式、Clippy 与单元测试（需将 PYO3_PYTHON 指向 Python 3.12）
cargo fmt --all --check
PYO3_PYTHON="$(uv python find --managed-python --no-project 3.12)" cargo clippy --locked --all-targets -- -D warnings
PYO3_PYTHON="$(uv python find --managed-python --no-project 3.12)" cargo test --locked

# Python 单元测试与分支覆盖率
uv run --no-sync pytest -q -rs --maxfail=1 --cov=nonebot.adapters.teamspeak --cov-branch --cov-report=term-missing

# 文档站点严格构建
uv run --locked --only-group docs zensical build --strict

# GitHub Actions 工作流校验
uvx --from actionlint-py==1.7.12.25 actionlint .github/workflows/*.yml
```

- 仓库提供 [.pre-commit-config.yaml](.pre-commit-config.yaml) 供本地 `prek` / `pre-commit` 执行 `ruff check`、`ruff format --check` 与 `cargo fmt --all --check`。
- 改动 `src/lib.rs`、`Cargo.toml` 或 `Cargo.lock` 后，需重新编译扩展模块再运行 Python 测试（例如 `uv sync --locked --reinstall-package nonebot-adapter-teamspeak`）。
- 改动 `.github/ci-plan.sh` 或工作流文件时，保持未识别路径 fail-closed（回退到完整构建）的原则。

## 测试规范

### 测试分层

- **单元测试**（`tests/test_adapter.py`、`tests/test_config.py`、`tests/test_event.py`、`tests/test_query.py`）：不依赖真实 TeamSpeak 服务端，通过 `pytest`、`pytest-mock` 与 `nonebug` 验证可观测行为、错误处理与并发边界。
- **类型契约测试**（`tests/test_typing.py`）：在 `TYPE_CHECKING` 下使用 `assert_type` 验证公共 API、事件字段、`Bot.call_api` 重载与 `_native.Session` 签名，并由 `ty` 和 `pyrefly` 同时检查。
- **实机集成测试**（`tests/test_live.py`）：默认跳过，仅在显式提供 `TS_TEST_ADDRESS`、`TS_TEST_CHANNEL`（以及管理测试所需的 `TS_TEST_TOKEN`、`TS_TEST_QUERY`）时运行。仅限在隔离或一次性测试服务器执行，不要指向生产频道。
- **Rust 单元测试**（`src/lib.rs` 中 `#[cfg(test)]`）：覆盖无需网络即可验证的原生边界逻辑（如安全等级范围与身份往返解析）。

### 测试约束

- 禁止导入标准库 `unittest`（Ruff 已通过 `flake8-tidy-imports.banned-api` 禁用）；统一使用 `pytest` 断言与 `pytest-mock` 的 `mocker` fixture。
- 测试关注公共契约、异常类型与边界条件，避免为常量字面量或内部实现细节编写脆弱的重复测试；优先将同类输入折叠到 `@pytest.mark.parametrize` 中。
- 维持高语句与分支覆盖率（CI 启用 `--cov-branch` 并上传 Codecov）。新增逻辑分支时同步补齐对应测试，不要引入无法触达的死分支。

## 架构与 API 约定

### Python 与 Rust 职责边界

- `src/lib.rs` 中的 `Session` 只负责单次 UDP 连接、底层消息收发、缓存快照与原始命令执行；**重连策略、身份文件持久化、NoneBot 事件分发与 ServerQuery 均由 Python 层负责**。
- 修改 `src/lib.rs` 中任何 `#[pyfunction]`、`#[pyclass]` 或 `#[pymethods]` 的签名、属性或返回结构时，必须同步更新 [nonebot/adapters/teamspeak/_native.pyi](nonebot/adapters/teamspeak/_native.pyi) 与 [tests/test_typing.py](tests/test_typing.py)。
- `src/lib.rs` 的错误映射保持稳定：服务端拒绝返回 `PyRuntimeError`（Python 转为 `ActionFailed`），身份或参数非法返回 `PyValueError`，连接断开或超时返回 `PyConnectionError`（Python 转为 `NetworkError`）。

### NoneBot2 适配器规范

适配器遵循 [nonebot/nonebot2#2435](https://github.com/nonebot/nonebot2/issues/2435) 中适用于本协议的约定：

- **驱动器无关**：本适配器通过内嵌 UDP 客户端与独立 SSH/Raw TCP ServerQuery 通信，不依赖 HTTP 或 WebSocket 驱动器，不得在 `Adapter.__init__` 中强制要求特定驱动器 Mixin。
- **异常体系**：所有适配器抛出的协议异常均须使用 [exception.py](nonebot/adapters/teamspeak/exception.py) 中继承自 `nonebot.exception` 基类的 `TeamSpeakAdapterException`、`NetworkError`、`ActionFailed`、`ApiNotAvailable`，保持对捕获 `nonebot.exception.*` 的插件向后兼容。
- **事件与消息段**：
  - `Event` 包含 UTC `time: datetime`；`MessageEvent` 包含 `message_id`、`reply`、`message`、`original_message` 与 `to_me`。
  - 频道消息的 `@昵称` 与 `NICKNAME` 前缀剥离在 `Bot.handle_event()` 中执行，`original_message` 必须保留原始文本。
  - `MessageSegment.text()` 返回 `Text(MessageSegment)` 子类，且 `data` 结构固定为 `{"text": str}`。
- **`Bot` 接口与类型**：
  - 所有内置 API 均提供带完整类型标注的具名异步方法，并在 `Bot.call_api()` 上维护字面量 `@overload`。
  - `Bot.adapter` 收窄为 `Adapter` 类型；`Bot.__getattr__` 对未知非双下划线属性抛出 `NotImplementedError`，禁止隐式动态 API 调用。
- **日志**：统一通过 [utils.py](nonebot/adapters/teamspeak/utils.py) 导出的 `log` 输出日志，用户输入与外部字符串写入日志前须经 `escape_tag` 转义。

### 类型标注与代码风格

- Python 代码同时满足 `ruff`（含 `ANN`、`ASYNC`、`B`、`PTH`、`RET`、`RUF`、`S` 等规则）、`ty`（`all = "error"`）与 `pyrefly`（`preset = "strict"`，含 `missing-override-decorator`、`unused-coroutine`、`unused-ignore`）。
- 行宽上限 100 字符，使用双引号与 4 空格缩进；`typing_extensions` 按标准库分组排序（由 Ruff isort 配置管理）。
- 避免无明确错误码的宽泛 `# type: ignore`；确需抑制特定检查器规则时，使用带精确规则名的工具专属注释并说明原因。

### 安全与凭据约束

- 密码、权限密钥（`server_token`）和身份私钥（`identity`）必须使用 `SecretStr`，配置模型启用 `hide_input_in_errors=True` 与 `extra="forbid"`，禁止在日志、异常信息或 `repr` 中泄露凭据原文。
- 身份文件读写拒绝符号链接与非普通文件，创建新身份目录使用 `0o700` 权限并以临时文件 + `os.link` 原子发布；无显式配置时先兼容读取旧版 `.teamspeak/<self_id>.identity`，再回退到 Localstore 数据目录。
- `query.py` 的命令与参数编码统一校验命令名、flag 与参数名（拒绝 `return_code` 与 NUL 字节），并复用 `_native.escape` / `_native.unescape`；`asyncssh` 仅在执行 SSH ServerQuery 时按需导入，默认校验 `known_hosts`。
- 同一 `Bot` 的 `server_query` 请求通过 `_query_lock` 串行并限流（至少间隔 1 秒），等待锁后重新检查会话是否仍在线。

## 文档与发版约定

- 公共文档、README、Release Notes 与提交信息默认使用中文；代码注释保持简洁的英文。
- 新增或修改配置项、公共导出符号、管理命令或异常行为时，同步更新 [README.md](README.md) 与 [docs/](docs/) 下对应页面，并通过 `zensical build --strict` 验证无断链和语法警告。
- 升级版本时必须同步修改 4 个文件并保持一致：[pyproject.toml](pyproject.toml)、[Cargo.toml](Cargo.toml)、[uv.lock](uv.lock)、[Cargo.lock](Cargo.lock)。
- 正式发布通过推送与版本号匹配的签名标签 `vX.Y.Z` 触发（CI 会校验 `GITHUB_REF_NAME == v$(uv version --short)`），依次完成全量检查、4 平台 `cp312-abi3` Wheel 与 sdist 构建、PyPI 发布和 GitHub Release 创建。Release Notes 面向用户撰写，重点说明升级影响、新增能力与兼容性提示，而非逐条罗列内部提交。
