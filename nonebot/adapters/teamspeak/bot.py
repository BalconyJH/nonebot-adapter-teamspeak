import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal, Unpack, overload, override

from nonebot.exception import ActionFailed
from nonebot.message import handle_event

from nonebot.adapters import Adapter as BaseAdapter
from nonebot.adapters import Bot as BaseBot
from nonebot.adapters import Event as BaseEvent
from nonebot.adapters import Message as BaseMessage
from nonebot.adapters import MessageSegment as BaseSegment

from ._native import Session
from .event import ChannelMessageEvent, MessageEvent, PrivateMessageEvent
from .types import ChannelMessageArgs, CommandArgs, Params, PrivateMessageArgs, QueryArgs, Rows
from .types import Content as Content


@dataclass(frozen=True, slots=True)
class Channel:
    channel_id: int
    parent_id: int
    name: str


@dataclass(frozen=True, slots=True)
class ChannelClient:
    client_id: int
    nickname: str
    uid: str | None


class Bot(BaseBot):
    """一个 TeamSpeak 登录会话。断线重连后会获得新的 Bot 对象。"""

    def __init__(self, adapter: BaseAdapter, self_id: str, session: Session) -> None:
        super().__init__(adapter, self_id)
        self._session = session
        self._query_lock = asyncio.Lock()
        self._next_query = 0.0
        self.client_id: int = session.client_id
        self.uid: str = session.uid
        self.server_version: str = session.server_version

    @property
    def channel_id(self) -> int:
        return self._session.channel_id

    @property
    def nickname(self) -> str:
        return self._session.nickname

    async def handle_event(self, event: MessageEvent) -> None:
        await handle_event(self, event)

    @overload
    async def call_api(self, api: Literal["get_channel_list"]) -> list[Channel]: ...

    @overload
    async def call_api(self, api: Literal["get_channel_clients"]) -> list[ChannelClient]: ...

    @overload
    async def call_api(
        self, api: Literal["send_channel_message"], **data: Unpack[ChannelMessageArgs]
    ) -> None: ...

    @overload
    async def call_api(
        self, api: Literal["send_private_message"], **data: Unpack[PrivateMessageArgs]
    ) -> None: ...

    @overload
    async def call_api(
        self, api: Literal["client_command"], **data: Unpack[CommandArgs]
    ) -> Rows: ...

    @overload
    async def call_api(self, api: Literal["server_query"], **data: Unpack[QueryArgs]) -> Rows: ...

    @overload
    async def call_api(self, api: str, **data: object) -> object: ...

    @override
    async def call_api(self, api: str, **data: object) -> object:
        """通过 NoneBot 钩子调用 API。动态名称的结果需由调用者收窄。"""
        return await super().call_api(api, **data)

    @override
    async def send(
        self,
        event: BaseEvent,
        message: str | BaseMessage[Any] | BaseSegment[Any],
        *,
        at_sender: bool = False,
        **kwargs: object,
    ) -> None:
        """回复事件来源。频道消息可通过 at_sender=True 添加昵称前缀。"""
        if not isinstance(event, MessageEvent) or event.self_id != self.self_id:
            raise ValueError("Expected a TeamSpeak message addressed to this bot")
        if event.client_id != self.client_id:
            raise ActionFailed(self.type, "Event belongs to an earlier connection")
        if isinstance(event, PrivateMessageEvent):
            await self.send_private_message(
                event.invoker_id, str(message), uid=event.invoker_uid or None
            )
        elif isinstance(event, ChannelMessageEvent):
            prefix = f"@{event.invoker_name} " if at_sender else ""
            await self.send_channel_message(prefix + str(message), channel_id=event.channel_id)
        else:
            raise ValueError("Unknown TeamSpeak message type")

    async def send_channel_message(
        self, message: Content, *, channel_id: int | None = None
    ) -> None:
        """向当前频道发送文本。指定 channel_id 时会校验当前频道。"""
        await self.call_api("send_channel_message", message=message, channel_id=channel_id)

    async def send_private_message(
        self, client_id: int, message: Content, *, uid: str | None = None
    ) -> None:
        """按在线客户端编号发送私聊。可附带 UID 检查可见用户的身份。"""
        await self.call_api("send_private_message", client_id=client_id, message=message, uid=uid)

    async def get_channel_list(self) -> list[Channel]:
        return await self.call_api("get_channel_list")

    async def get_channel_clients(self) -> list[ChannelClient]:
        return await self.call_api("get_channel_clients")

    async def use_privilege_key(self, token: str) -> None:
        """为当前客户端兑换一次性权限密钥。"""
        if not token.strip():
            raise ValueError("Empty privilege key")
        await self.client_command("privilegekeyuse", {"token": token})

    async def client_command(
        self,
        command: str,
        params: Params | None = None,
        *,
        flags: Sequence[str] = (),
        rows: Sequence[Params] = (),
    ) -> Rows:
        """使用当前 UDP 客户端权限执行命令。"""
        return await self.call_api(
            "client_command", command=command, params=params, flags=flags, rows=rows
        )

    async def server_query(
        self,
        command: str,
        params: Params | None = None,
        *,
        flags: Sequence[str] = (),
        rows: Sequence[Params] = (),
        instance: bool = False,
    ) -> Rows:
        """使用独立 ServerQuery 账号执行命令。instance=True 跳过选服。"""
        return await self.call_api(
            "server_query",
            command=command,
            params=params,
            flags=flags,
            rows=rows,
            instance=instance,
        )
