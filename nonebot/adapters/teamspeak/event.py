from __future__ import annotations

from datetime import UTC, datetime
from typing import Final, Literal, override

from nonebot.utils import escape_tag
from pydantic import Field

from nonebot.adapters import Event as BaseEvent

from .message import Message

_PRIVATE_MODE: Final = 1
_CHANNEL_MODE: Final = 2


class Event(BaseEvent):
    """TeamSpeak 事件基类。"""

    time: datetime = Field(default_factory=lambda: datetime.now(UTC))


class MessageEvent(Event):
    """TeamSpeak 消息事件。"""

    self_id: str
    client_id: int
    channel_id: int
    target_mode: Literal[1, 2]
    invoker_id: int
    invoker_uid: str
    invoker_name: str
    message_id: str = ""
    reply: None = None
    message: Message
    original_message: Message
    to_me: bool = False

    @override
    def get_type(self) -> Literal["message"]:
        return "message"

    @override
    def get_event_name(self) -> Literal["message", "channel_message", "private_message"]:
        return "message"

    @override
    def get_event_description(self) -> str:
        return (
            f"Message from {escape_tag(self.invoker_name)} "
            f"({escape_tag(self.invoker_uid)}): "
            f"{escape_tag(str(self.original_message))}"
        )

    @override
    def get_user_id(self) -> str:
        return self.invoker_uid or f"clid-{self.invoker_id}"

    @override
    def get_message(self) -> Message:
        return self.message

    @override
    def is_tome(self) -> bool:
        return self.to_me


class ChannelMessageEvent(MessageEvent):
    """TeamSpeak 频道消息事件。"""

    @override
    def get_event_name(self) -> Literal["channel_message"]:
        return "channel_message"

    @override
    def get_session_id(self) -> str:
        return f"bot:{self.self_id}:channel:{self.channel_id}:user:{self.get_user_id()}"


class PrivateMessageEvent(MessageEvent):
    """TeamSpeak 私聊消息事件。"""

    @override
    def get_event_name(self) -> Literal["private_message"]:
        return "private_message"

    @override
    def get_session_id(self) -> str:
        return f"bot:{self.self_id}:private:{self.get_user_id()}"


def make_event(
    channel_id: int,
    target_mode: int,
    invoker_id: int,
    invoker_uid: str,
    invoker_name: str,
    text: str,
    *,
    self_id: str,
    client_id: int,
    pinned_channel: int | None = None,
) -> ChannelMessageEvent | PrivateMessageEvent | None:
    """构造 TeamSpeak 消息事件，忽略机器人自身和非私聊/频道消息。"""

    if invoker_id == client_id:
        return None
    event_class: type[ChannelMessageEvent | PrivateMessageEvent]
    mode: Literal[1, 2]
    if target_mode == _CHANNEL_MODE:
        if pinned_channel is not None and pinned_channel != channel_id:
            return None
        to_me = False
        event_class, mode = ChannelMessageEvent, _CHANNEL_MODE
    elif target_mode == _PRIVATE_MODE:
        to_me = True
        event_class, mode = PrivateMessageEvent, _PRIVATE_MODE
    else:
        return None

    return event_class(
        self_id=self_id,
        client_id=client_id,
        channel_id=channel_id,
        target_mode=mode,
        invoker_id=invoker_id,
        invoker_uid=invoker_uid,
        invoker_name=invoker_name,
        message=Message(text),
        original_message=Message(text),
        to_me=to_me,
    )
