from datetime import UTC, datetime

from pydantic import TypeAdapter
import pytest

from nonebot.adapters.teamspeak import (
    ChannelMessageEvent,
    Message,
    MessageEvent,
    MessageSegment,
    PrivateMessageEvent,
    Text,
)
from nonebot.adapters.teamspeak.event import make_event


def event_for(
    text: str, *, mode: int = 2, sender: int = 100, uid: str = "alice"
) -> MessageEvent | None:
    return make_event(
        self_id="100",
        client_id=7,
        channel_id=42,
        target_mode=mode,
        invoker_id=sender,
        invoker_uid=uid,
        invoker_name="<red>Alice</red>",
        text=text,
    )


def test_channel_event_fields() -> None:
    event = event_for("@Bot /ping")
    assert isinstance(event, ChannelMessageEvent)
    assert isinstance(event.time, datetime) and event.time.tzinfo is UTC
    assert event.message_id == ""
    assert event.reply is None
    assert event.get_type() == "message"
    assert event.get_event_name() == "channel_message"
    assert event.get_plaintext() == "@Bot /ping"
    assert event.is_tome() is False
    assert str(event.original_message) == "@Bot /ping"
    assert event.get_session_id() == "bot:100:channel:42:user:alice"


def test_private_message_preserves_text_and_escapes_logs() -> None:
    event = event_for("@Bot <blue>hello", mode=1, uid="")
    assert isinstance(event, PrivateMessageEvent)
    assert event.is_tome() and event.get_plaintext() == "@Bot <blue>hello"
    assert event.get_session_id() == "bot:100:private:clid-100"
    assert r"\<red>Alice\</red>" in event.get_log_string()
    assert r"\<blue>hello" in event.get_log_string()


def test_ignore_self_and_broadcast() -> None:
    assert event_for("self", sender=7) is None
    assert event_for("broadcast", mode=3) is None


def test_text_segments() -> None:
    assert str(MessageSegment("text", {"text": "raw"})) == "raw"
    seg = MessageSegment.text("hello")
    assert isinstance(seg, Text)
    assert str(seg) == "hello"
    message = seg + " world"
    assert isinstance(message, Message)
    assert str(message) == "hello world"
    validate = TypeAdapter(Message).validate_python
    validated = validate({"type": "text", "data": {"text": "hello"}})
    assert validated == Message("hello")
    assert isinstance(validated[0], Text)
    with pytest.raises(ValueError, match="Unsupported"):
        validate({"type": "image"})
    with pytest.raises(ValueError, match=r"data\.text"):
        validate({"type": "text", "data": {"text": None}})


def test_pinned_channel_filters_only_channel_messages() -> None:
    def make(mode: int) -> MessageEvent | None:
        return make_event(
            99,
            mode,
            3,
            "uid",
            "Alice",
            "hi",
            self_id="demo",
            client_id=1,
            pinned_channel=42,
        )

    assert make(2) is None
    event = make(1)
    assert isinstance(event, PrivateMessageEvent)
    event.message.clear()
    assert str(event.original_message) == "hi"
