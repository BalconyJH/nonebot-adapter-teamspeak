"""NoneBot2 TeamSpeak 客户端适配器。"""

from .adapter import Adapter
from .bot import Bot, Channel, ChannelClient
from .config import ClientConfig, Config, ServerQueryConfig
from .event import ChannelMessageEvent, Event, MessageEvent, PrivateMessageEvent
from .exception import ActionFailed, ApiNotAvailable, NetworkError, TeamSpeakAdapterException
from .message import Message, MessageSegment, Text
from .types import Content, Params, Rows

__all__ = [
    "ActionFailed",
    "Adapter",
    "ApiNotAvailable",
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
    "NetworkError",
    "Params",
    "PrivateMessageEvent",
    "Rows",
    "ServerQueryConfig",
    "TeamSpeakAdapterException",
    "Text",
]
