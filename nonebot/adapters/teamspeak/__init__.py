"""NoneBot2 TeamSpeak 客户端适配器。"""

from .adapter import Adapter
from .bot import Bot, Channel, ChannelClient
from .config import ClientConfig, Config, ServerQueryConfig
from .event import ChannelMessageEvent, Event, MessageEvent, PrivateMessageEvent
from .message import Message, MessageSegment
from .types import Content, Params, Rows

__all__ = [
    "Adapter",
    "Bot",
    "Channel",
    "ChannelClient",
    "ChannelMessageEvent",
    "ClientConfig",
    "Config",
    "Content",
    "Event",
    "Message",
    "MessageEvent",
    "MessageSegment",
    "Params",
    "PrivateMessageEvent",
    "Rows",
    "ServerQueryConfig",
]
