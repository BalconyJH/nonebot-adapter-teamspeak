from pathlib import Path

from nonebot.matcher import Matcher

import nonebot
from nonebot import on_command
from nonebot.adapters.teamspeak import Adapter

nonebot.init(_env_file=Path(__file__).resolve().parents[1] / ".env")
nonebot.get_driver().register_adapter(Adapter)

ping = on_command("ping")


@ping.handle()
async def handle_ping(matcher: Matcher) -> None:
    await matcher.finish("pong")


nonebot.run()
