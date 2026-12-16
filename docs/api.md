# 插件 API

在已注册适配器的项目中加载下面的插件。用户在频道发送 `@NoneBot /hello` 或私聊发送 `/hello` 后，机器人会在原会话回复。

```python
from nonebot import on_command
from nonebot.adapters.teamspeak import Bot, MessageEvent

hello = on_command("hello")


@hello.handle()
async def reply(bot: Bot, event: MessageEvent) -> None:
    await bot.send(event, f"你好，{event.invoker_name}！")
```

## 选择事件和用户标识

`MessageEvent` 同时接收频道消息和私聊。只处理一种来源时，使用 `ChannelMessageEvent` 或 `PrivateMessageEvent`。适配器过滤机器人自己的消息。

| 字段或方法 | 含义 |
| --- | --- |
| `event.original_message` | 收到的完整消息，保留昵称前缀 |
| `event.get_plaintext()` | 解析后的纯文本。例如频道消息 `@NoneBot /hello` 返回 `/hello` |
| `event.is_tome()` | 私聊或以机器人昵称、`@昵称` 加分隔符开头的频道消息为真。匹配当前昵称和 NoneBot 的 `NICKNAME` |
| `event.invoker_name` | 发送者的显示昵称 |
| `event.invoker_id` | 发送者的在线编号，适合本次会话内的操作 |
| `event.invoker_uid` | 发送者的 TeamSpeak UID，缺失时为空字符串。授权前必须检查非空 |
| `event.get_user_id()` | 优先返回 UID，缺失时回退到 `clid-<编号>` |
| `event.channel_id` | 收到消息时机器人所在的频道 |

频道会话按机器人、频道和用户隔离，私聊按机器人和用户隔离。断线重连会创建新的 Bot。后台任务应按 `self_id` 重新获取当前 Bot，避免沿用旧会话的事件和在线编号。

## 发送消息和查询频道

可通过 `bot.nickname`、`bot.uid`、`bot.client_id`、`bot.channel_id` 和 `bot.server_version` 读取当前连接信息。以下方法均需 `await`。消息支持字符串、`Message` 和 `MessageSegment.text(...)`，保留 BBCode 原文。

| 调用 | 行为 |
| --- | --- |
| `bot.send(event, message)` | 回复原会话。频道回复可传 `at_sender=True` 添加昵称前缀 |
| `bot.send_channel_message(message, channel_id=2)` | 向当前频道发送。可选编号只校验频道，不会切换频道 |
| `bot.send_private_message(client_id, message, uid=uid)` | 按在线编号私聊。传入 UID 时，仅在缓存可见对方 UID 时比对 |
| `bot.get_channel_list()` | 返回缓存中的 `Channel` 列表，含 `channel_id`、`parent_id` 和 `name` |
| `bot.get_channel_clients()` | 返回当前频道可见的 `ChannelClient` 列表，含 `client_id`、`nickname` 和可选的 `uid` |

空消息或含 NUL 的文本会触发 `ValueError`。频道不符或服务端拒绝操作时抛出 `ActionFailed`。连接失效时抛出 `NetworkError`。

### 类型提示

`Content`、`Params` 和 `Rows` 可直接从 `nonebot.adapters.teamspeak` 导入。使用 `bot.call_api()` 时，类型检查器能根据六个内置 API 的名称字面量推断返回值。动态字符串的返回值为 `object`，需要先判断类型。优先调用具名方法，可以同时检查参数名和参数类型。

```python
from nonebot.adapters.teamspeak import Bot, Channel, Params, Rows
from nonebot.adapters.teamspeak.types import QueryArgs


async def inspect_server(bot: Bot) -> tuple[list[Channel], Rows]:
    channels = await bot.call_api("get_channel_list")
    params: Params = {"clid": bot.client_id}
    args: QueryArgs = {"command": "clientinfo", "params": params}
    return channels, await bot.call_api("server_query", **args)
```

`Params` 的值支持字符串、整数和布尔值。不同命令的返回字段不同，`Rows` 中每行都是 `dict[str, str]`，读取数字字段时需要自行转换。

## 服务器管理

先按[管理员与 ServerQuery](admin.md)配置权限，再从插件调用。给机器人授权后，仍需在插件里限制可触发操作的用户。

| 调用 | 使用场景 |
| --- | --- |
| `await bot.use_privilege_key(token)` | 为在线机器人兑换一次性密钥，成功时返回 `None` |
| `await bot.client_command("servergrouplist")` | 使用当前客户端身份查看服务器组 |
| `await bot.server_query("serverinfo")` | 使用 Query 账号读取选定虚拟服务器的信息 |
| `await bot.server_query("serverlist", instance=True)` | 跳过选服，查询整个实例 |

命令参数、批量操作、返回值和错误码见[管理命令示例](admin.md#commands)。

### 按 UID 限制管理命令 {#authorize}

下面的 `/tsinfo` 仅响应指定机器人的授权私聊。把 `demo` 和 UID 替换成实际值。服务器返回的信息只发给通过校验的请求者。

```python
from nonebot import on_command
from nonebot.exception import ActionFailed, NetworkError
from nonebot.adapters.teamspeak import Bot, PrivateMessageEvent

allowed = {"demo": {"替换为管理员的完整 TeamSpeak UID"}}
tsinfo = on_command("tsinfo")


@tsinfo.handle()
async def show_server(bot: Bot, event: PrivateMessageEvent) -> None:
    uid = event.invoker_uid
    if not uid or uid not in allowed.get(bot.self_id, set()):
        return

    try:
        rows = await bot.server_query("serverinfo")
    except (ActionFailed, NetworkError):
        await bot.send(event, "查询失败，请检查 Query 权限和连接。")
        return

    if rows:
        await bot.send(event, f"当前服务器编号为 {rows[0]['virtualserver_id']}")
```

示例只执行固定的只读命令。为写操作设置单独的权限检查，避免直接执行聊天文本或将密钥、账号密码和完整管理响应写入日志。
