# NoneBot Adapter TeamSpeak

让 NoneBot2 以独立客户端加入 TeamSpeak 频道，响应频道消息和私聊。只想先试试收发消息，可以直接[运行仓库示例](#run-example)。

## TeamSpeak 支持矩阵

| 服务端实测版本 | 频道文字与私聊 | 管理员 Token | ServerQuery |
| --- | :---: | :---: | :---: |
| TS3 `3.13.9` | ✅ | ✅ | SSH、Raw TCP |
| TS6 `6.0.0-beta15` | ✅ | ✅ | SSH |

日常聊天无需桌面客户端或 ServerQuery 账号。支持查询频道和当前频道成员、保存身份、断线重连和多客户端登录。暂不支持语音通话。

## 快速开始 {#quickstart}

### 1. 安装

需要 Python 3.12 或更高版本。在已有的 NoneBot 项目中任选一种方式安装。

```sh
uv add nonebot-adapter-teamspeak
# 或
nb adapter install nonebot-adapter-teamspeak
```

从源码安装时，先安装 [Rust](https://rustup.rs/)，再在机器人项目目录运行 `uv add /path/to/nonebot-adapter-teamspeak`。将路径替换为本地仓库目录。

### 2. 配置服务器

在项目的 `.env` 中添加一行，把 `address` 换成服务器地址和语音 UDP 端口。

```dotenv
TEAMSPEAK_CLIENTS=[{"self_id":"demo","address":"127.0.0.1:9987","nickname":"NoneBot"}]
```

未指定频道时，机器人会加入服务器的默认频道。要指定频道，在客户端对象中添加 `"channel_id":2`。每个客户端同时加入一个频道，监听多个频道时请为每个客户端设置不同的 `self_id` 和昵称。

新身份默认保存在 Localstore 数据目录的 `teamspeak/` 下，升级时沿用已有的 `.teamspeak/demo.identity`。请备份[身份文件](configuration.md#identities)，避免将私钥提交到版本库。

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

## 运行仓库示例 {#run-example}

安装 [uv](https://docs.astral.sh/uv/) 和 [Rust](https://rustup.rs/)。在仓库根目录参考 `.env.example` 创建 `.env`，保留已有配置。独立运行示例时可使用以下配置。

```dotenv
DRIVER=~none
TEAMSPEAK_CLIENTS=[{"self_id":"demo","address":"127.0.0.1:9987","nickname":"NoneBot"}]
```

```sh
uv run --locked python examples/bot.py
```

示例已注册 `/ping`，无需再次添加处理器。可在插件中读取 `bot.server_version` 核对实际连接的服务端。

## 下一步

- [配置与 Docker 部署](configuration.md)涵盖入服密码、固定频道、多客户端和身份迁移。
- [管理员与 ServerQuery](admin.md)说明如何兑换密钥、验证权限和使用独立管理账号。
- [插件 API](api.md)介绍消息事件、原会话回复、成员查询和异常处理。
