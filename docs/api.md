# 插件接口

在已注册适配器的项目中加载以下插件。频道和私聊发送 `/hello` 都会收到原会话回复。

```python
from nonebot import on_command
from nonebot.adapters.teamspeak import Bot, MessageEvent

hello = on_command("hello")


@hello.handle()
async def reply(bot: Bot, event: MessageEvent) -> None:
    await bot.send(event, f"你好，{event.invoker_name}！")
```

## 消息事件

注入 `MessageEvent` 接收两种来源，或使用 `ChannelMessageEvent`、`PrivateMessageEvent` 限定来源。自身消息会被过滤。

- `event.original_message` 保留原文。频道中的 `@NoneBot /hello` 经昵称匹配后，`event.get_plaintext()` 返回 `/hello`。
- 私聊、以昵称或 `@昵称` 加分隔符开头的频道消息满足 `event.is_tome()`。昵称包含当前机器人昵称和 NoneBot 的 `NICKNAME`。
- `event.invoker_id` 是发送者的在线编号。`event.get_user_id()` 优先返回 UID，缺失时回退到 `clid-<编号>`。长期授权应检查非空的 `event.invoker_uid`。
- `event.channel_id` 是收消息时机器人所在的频道。频道会话按机器人、频道和用户隔离，私聊按机器人和用户隔离。

## Bot 方法

发送支持字符串、`Message` 和 `MessageSegment.text(...)`，保留 BBCode 原文。以下调用均需 `await`。

| 调用 | 行为 |
| --- | --- |
| `bot.send(event, message)` | 回复原会话，频道内可用 `at_sender=True` 添加昵称前缀 |
| `bot.send_channel_message(message, channel_id=2)` | 向当前频道发送。可选编号只做校验，不切换频道 |
| `bot.send_private_message(client_id, message, uid=uid)` | 按在线编号私聊。提供 UID 时，仅在缓存中能查到对方 UID 时比对 |
| `bot.get_channel_list()` | 返回缓存的频道列表，含 `channel_id`、`parent_id`、`name` |
| `bot.get_channel_clients()` | 返回当前频道可见成员，含 `client_id`、`nickname` 和可选的 `uid` |

发送空文本或含 NUL 的文本会抛出 `ValueError`。频道不符或服务器拒绝操作会抛出 `ActionFailed`。连接失效时会抛出 `NetworkError`，重连后应重新获取 Bot。
