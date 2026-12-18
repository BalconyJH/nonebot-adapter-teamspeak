from __future__ import annotations

from collections.abc import Iterable
from typing import override

from nonebot.adapters import Message as BaseMessage
from nonebot.adapters import MessageSegment as BaseMessageSegment


class MessageSegment(BaseMessageSegment["Message"]):
    """TeamSpeak 文本消息段。"""

    @classmethod
    @override
    def get_message_class(cls) -> type[Message]:
        return Message

    @staticmethod
    def text(text: str) -> Text:
        return Text("text", {"text": text})

    @override
    def __str__(self) -> str:
        return str(self.data.get("text", ""))

    @override
    def is_text(self) -> bool:
        return self.type == "text"

    @classmethod
    @override
    def _validate(cls, value: object) -> Text:
        segment = super()._validate(value)
        if not segment.is_text():
            raise ValueError(f"Unsupported message segment type: {segment.type!r}")
        if not isinstance(segment.data, dict):
            raise ValueError("A text segment requires a string in data.text")
        text = segment.data.get("text")
        if not isinstance(text, str):
            raise ValueError("A text segment requires a string in data.text")
        return Text("text", {"text": text})


class Text(MessageSegment):
    """TeamSpeak 纯文本消息段。"""

    @override
    def __str__(self) -> str:
        return str(self.data["text"])


class Message(BaseMessage[MessageSegment]):
    """仅保存 TeamSpeak 原始文本的消息。"""

    @classmethod
    @override
    def get_segment_class(cls) -> type[MessageSegment]:
        return MessageSegment

    @staticmethod
    @override
    def _construct(msg: str) -> Iterable[MessageSegment]:
        yield MessageSegment.text(msg)
