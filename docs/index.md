# NoneBot TeamSpeak 适配器

用普通客户端身份接入 TeamSpeak 频道文字和私聊。无需 ServerQuery 账号或桌面客户端。适配器不处理语音和全服广播。

## 运行示例

从源码运行需要 Python 3.12+、[uv](https://docs.astral.sh/uv/) 和稳定版 [Rust](https://rustup.rs/)。在项目根目录将 `.env.example` 复制为 `.env`，已有配置时保留原文件。将地址改为你的服务器和 UDP 语音端口。

```dotenv
DRIVER=~none
TEAMSPEAK_CLIENTS=[{"self_id":"demo","address":"127.0.0.1:9987","nickname":"NoneBot"}]
```

```sh
uv run --locked python examples/bot.py
```

等日志显示已连接，在同一频道发送 `@NoneBot /ping` 或私聊发送 `/ping`，应收到 `pong`。按 Ctrl+C 退出。需要指定频道或密码时，见[配置与兼容性](configuration.md)。

## 接入已有项目

在机器人项目中运行 `uv add ../nonebot-adapter-teamspeak`，按实际位置调整源码路径。也可以传入匹配平台的 wheel，此时无需 Rust。

保留现有驱动，在 `.env` 中添加 `TEAMSPEAK_CLIENTS`。在 `nonebot.init()` 之后、`nonebot.run()` 之前注册适配器。

```python
import nonebot
from nonebot.adapters.teamspeak import Adapter

nonebot.get_driver().register_adapter(Adapter)
```

注册后可以[编写第一个命令插件](api.md)。
