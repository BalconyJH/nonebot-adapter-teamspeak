from __future__ import annotations

import re
from typing import Final, Literal, override

from nonebot.utils import escape_tag

from nonebot.adapters import Event as BaseEvent

from .message import Message

_PRIVATE_MODE: Final = 1
_CHANNEL_MODE: Final = 2
_ADDRESS_SEPARATOR = re.compile(r"^[\s,，:：;；]+")


class Event(BaseEvent):
    """TeamSpeak 事件基类。"""


class MessageEvent(Event):
    """TeamSpeak 消息事件。"""

    self_id: str
    client_id: int
    channel_id: int
    target_mode: Literal[1, 2]
    invoker_id: int
    invoker_uid: str
    invoker_name: str
    message: Message
    original_message: Message
    to_me: bool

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


def _strip_channel_address(
    text: str,
    nicknames: set[str],
) -> tuple[str, bool]:
    for nickname in sorted(nicknames - {""}, key=len, reverse=True):
        for prefix in (f"@{nickname}", nickname):
            if not text.startswith(prefix):
                continue
            remainder = text[len(prefix) :]
            separator = _ADDRESS_SEPARATOR.match(remainder)
            if not remainder:
                return "", True
            if separator:
                return remainder[separator.end() :], True
    return text, False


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
    nicknames: set[str],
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
        processed, to_me = _strip_channel_address(text, nicknames)
        event_class, mode = ChannelMessageEvent, _CHANNEL_MODE
    elif target_mode == _PRIVATE_MODE:
        processed, to_me = text, True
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
        message=Message(processed),
        original_message=Message(text),
        to_me=to_me,
    )
