<p align="center">
  <img src="docs/assets/mark.svg" width="180" height="180" alt="NoneBot × TeamSpeak">
</p>

<div align="center">

# NoneBot Adapter TeamSpeak

[![PyPI 版本](https://img.shields.io/pypi/v/nonebot-adapter-teamspeak?logo=pypi&logoColor=white)](https://pypi.org/project/nonebot-adapter-teamspeak/)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white)](#快速开始)
[![CI 状态](https://img.shields.io/github/actions/workflow/status/BalconyJH/nonebot-adapter-teamspeak/ci.yml?branch=main&label=CI&logo=githubactions&logoColor=white)](https://github.com/BalconyJH/nonebot-adapter-teamspeak/actions/workflows/ci.yml?query=branch%3Amain)
[![Codecov 覆盖率](https://img.shields.io/codecov/c/github/BalconyJH/nonebot-adapter-teamspeak/main?label=Codecov&logo=codecov&logoColor=white)](https://app.codecov.io/gh/BalconyJH/nonebot-adapter-teamspeak)
[![NoneBot 2.5+](https://img.shields.io/badge/NoneBot-2.5%2B-EA5252)](https://nonebot.dev/)
[![许可证](https://img.shields.io/github/license/BalconyJH/nonebot-adapter-teamspeak)](LICENSE)

[![类型检查：ty 和 Pyrefly](https://img.shields.io/badge/types-ty%20%2B%20Pyrefly-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![格式检查：Ruff 和 rustfmt](https://img.shields.io/badge/format-Ruff%20%2B%20rustfmt-654FF0?logo=ruff&logoColor=white)](.github/workflows/ci.yml)
[![文档部署](https://img.shields.io/github/deployments/BalconyJH/nonebot-adapter-teamspeak/github-pages?label=docs&logo=githubpages&logoColor=white)](https://balconyjh.github.io/nonebot-adapter-teamspeak/)
[![本地检查：prek](https://img.shields.io/badge/hooks-prek-F05032?logo=git&logoColor=white)](.pre-commit-config.yaml)

让 NoneBot2 以独立客户端加入 TeamSpeak 频道，响应频道消息和私聊。

[安装与运行](#快速开始) · [配置与 Docker 部署](docs/configuration.md) · [服务器管理](docs/admin.md) · [插件 API](docs/api.md) · [PyPI](https://pypi.org/project/nonebot-adapter-teamspeak/)

</div>

## TeamSpeak 支持矩阵

| 服务端实测版本 | 频道文字与私聊 | 管理员 Token | ServerQuery |
| --- | :---: | :---: | :---: |
| TS3 `3.13.9` | ✅ | ✅ | SSH、Raw TCP |
| TS6 `6.0.0-beta15` | ✅ | ✅ | SSH |

日常聊天无需桌面客户端或 ServerQuery 账号。支持查询频道和当前频道成员、保存身份、断线重连和多客户端登录。暂不支持语音通话。

## 快速开始

### 1. 安装

需要 Python 3.12 或更高版本。在已有的 NoneBot 项目中任选一种方式安装。

```sh
uv add nonebot-adapter-teamspeak
# 或
nb adapter install nonebot-adapter-teamspeak
```

想直接运行[示例机器人](examples/bot.py)，可参考 [`.env.example`](.env.example) 配置仓库根目录的 `.env`，然后运行 `uv run --locked python examples/bot.py`，也可使用 [Docker 部署](docs/configuration.md)。

### 2. 配置服务器

本适配器通过内嵌客户端（UDP）和可选 ServerQuery（SSH / Raw TCP）连接 TeamSpeak，**不依赖 HTTP 或 WebSocket 驱动器**，可搭配任意 NoneBot2 驱动器运行（纯 TeamSpeak 机器人可设置 `DRIVER=~none`）。

在项目的 `.env` 中添加一行，把 `address` 换成服务器地址和语音 UDP 端口。

```dotenv
TEAMSPEAK_CLIENTS=[{"self_id":"demo","address":"127.0.0.1:9987","nickname":"NoneBot"}]
```

未指定频道时，机器人会加入服务器的默认频道。要指定频道，在客户端对象中添加 `"channel_id":2`。每个客户端同时加入一个频道，监听多个频道时请为每个客户端设置不同的 `self_id` 和昵称。

新身份默认保存在 Localstore 数据目录的 `teamspeak/` 下，升级时沿用已有的 `.teamspeak/demo.identity`。请备份[身份文件](docs/configuration.md#identities)，避免将私钥提交到版本库。

### 3. 注册适配器并验证收发

在项目入口的 `nonebot.init()` 之后、`nonebot.run()` 之前加入以下代码。示例同时注册一个测试命令。

```python
import nonebot
from nonebot import on_command
from nonebot.adapters.teamspeak import Adapter
from nonebot.matcher import Matcher

nonebot.get_driver().register_adapter(Adapter)
ping = on_command("ping")


@ping.handle()
async def handle_ping(matcher: Matcher) -> None:
    await matcher.finish("pong")
```

启动项目，确认频道成员中出现 `NoneBot`。使用默认命令前缀时，在同一频道发送 `@NoneBot /ping`，或向机器人私聊发送 `/ping`，应在原会话收到 `pong`。

## 服务器管理

| 目标 | 客户端配置 | 插件调用 |
| --- | --- | --- |
| 给机器人身份授予权限组 | `server_token` 一次性权限密钥 | `await bot.client_command("servergrouplist")` |
| 使用独立账号管理服务器实例 | `server_query` 连接与账号信息 | `await bot.server_query("serverlist", instance=True)` |

两种方式可以同时使用。确认机器人已加入目标权限组后，从配置中移除一次性密钥并保留身份文件。管理操作和全服广播受对应账号权限限制，插件应校验调用者的 UID。

详见[管理员配置与命令示例](docs/admin.md)。

## 致谢

- [NoneBot2](https://github.com/nonebot/nonebot2) 提供了机器人框架和适配器接口。项目图标的设计参考了 [Adapter-QQ](https://github.com/nonebot/adapter-qq)。
- [tsclient-rs](https://github.com/Dr1mH4X/tsclient-rs) 实现了 TeamSpeak 客户端协议，也感谢它的上游项目 [teamspeak-js](https://github.com/honeybbq/teamspeak-js)。
- [PyO3](https://github.com/PyO3/pyo3) 让我们能在 Python 中调用 Rust 客户端。

## 许可证

本项目采用 [GNU Affero General Public License v3.0（AGPL-3.0）](LICENSE) 开源。
