from pydantic import TypeAdapter
import pytest

from nonebot.adapters.teamspeak import (
    ChannelMessageEvent,
    Message,
    MessageEvent,
    MessageSegment,
    PrivateMessageEvent,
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
        nicknames={"Bot"},
    )


@pytest.mark.parametrize(
    ("text", "expected", "addressed"),
    [
        ("@Bot， /ping", "/ping", True),
        ("Bot: [B]hello[/B]", "[B]hello[/B]", True),
        ("@Bot", "", True),
        ("Botany", "Botany", False),
    ],
)
def test_channel_address(text: str, expected: str, addressed: bool) -> None:
    event = event_for(text)
    assert isinstance(event, ChannelMessageEvent)
    assert event.get_type() == "message"
    assert event.get_event_name() == "channel_message"
    assert event.get_plaintext() == expected
    assert event.is_tome() is addressed
    assert str(event.original_message) == text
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
    message = MessageSegment.text("hello") + " world"
    assert isinstance(message, Message)
    assert str(message) == "hello world"
    validate = TypeAdapter(Message).validate_python
    assert validate({"type": "text", "data": {"text": "hello"}}) == Message("hello")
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
            nicknames={"Bot"},
            pinned_channel=42,
        )

    assert make(2) is None
    event = make(1)
    assert isinstance(event, PrivateMessageEvent)
    event.message.clear()
    assert str(event.original_message) == "hi"
