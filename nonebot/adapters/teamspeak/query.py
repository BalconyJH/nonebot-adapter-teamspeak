"""TeamSpeak command encoding and isolated ServerQuery sessions."""

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path
import re

from . import _native
from .config import ClientConfig, ServerQueryConfig, split_address
from .exception import ActionFailed, NetworkError
from .types import Params as Params
from .types import Rows as Rows

_NAME = re.compile(r"\w+", re.ASCII)


def _fields(params: Params) -> str:
    parts: list[str] = []
    for key, value in params.items():
        if not _NAME.fullmatch(key) or key.lower() == "return_code":
            raise ValueError("Invalid TeamSpeak parameter")
        text = str(int(value) if isinstance(value, bool) else value)
        if "\0" in text:
            raise ValueError("NUL in TeamSpeak parameter")
        parts.append(f"{key}={_native.escape(text)}")
    return " ".join(parts)


def encode(
    command: str, params: Params, flags: Sequence[str] = (), rows: Sequence[Params] = ()
) -> str:
    if not re.fullmatch("[a-z][a-z0-9_]*", command):
        raise ValueError("Invalid TeamSpeak command")
    if isinstance(flags, str) or any(not _NAME.fullmatch(f) for f in flags):
        raise ValueError("Invalid TeamSpeak flag")
    args = [command, *("-" + f for f in flags)]
    if params:
        args.append(_fields(params))
    if rows:
        args.append("|".join(map(_fields, rows)))
    return " ".join(args)


def _parse(row: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for part in row.split(" "):
        key, _, value = part.partition("=")
        if key:
            fields[key] = _native.unescape(value)
    return fields


async def _exchange(
    write: Callable[[bytes], object],
    readline: Callable[[], Awaitable[bytes]],
    commands: list[str],
) -> Rows:
    async def read() -> str:
        data = await readline()
        if not data:
            raise ConnectionError
        return data.decode().strip("\r\n")

    if await read() not in {"TS3", "TS6"}:
        raise ConnectionError
    await read()  # Welcome banner
    result: Rows = []
    for cmd in commands:
        result = []
        write((cmd + "\n").encode())
        while True:
            line = await read()
            if line.startswith("error "):
                status = _parse(line)
                code = status.get("id", "")
                if not code.isdecimal():
                    raise ConnectionError
                if code != "0":
                    command_name = cmd.split()[0]
                    raise ActionFailed(
                        f"ServerQuery {command_name} error {code}",
                        code=int(code),
                        command=command_name,
                    )
                break
            if line and not line.startswith("notify"):
                result.extend(_parse(row) for row in line.split("|"))
    return result


async def _ssh(query: ServerQueryConfig, commands: list[str]) -> Rows:
    import asyncssh

    try:
        async with (
            asyncssh.connect(
                query.host,
                query.port or 10022,
                username=query.username,
                password=query.password.get_secret_value(),
                known_hosts=str(query.known_hosts or Path.home() / ".ssh" / "known_hosts"),
                client_keys=None,
                agent_path=None,
                config=None,
            ) as conn,
            conn.create_process(encoding=None) as proc,
        ):
            return await _exchange(proc.stdin.write, proc.stdout.readline, commands)
    except asyncssh.PermissionDenied:
        raise ActionFailed("ServerQuery SSH authentication failed") from None
    except asyncssh.Error as exc:
        raise NetworkError(f"ServerQuery failed ({type(exc).__name__})") from None


async def _raw(query: ServerQueryConfig, commands: list[str]) -> Rows:
    login = encode(
        "login",
        {
            "client_login_name": query.username,
            "client_login_password": query.password.get_secret_value(),
        },
    )
    reader, writer = await asyncio.open_connection(
        query.host, query.port or 10011, limit=8 * 1024 * 1024
    )
    try:
        return await _exchange(writer.write, reader.readline, [login, *commands])
    finally:
        writer.close()
        await writer.wait_closed()


async def execute(config: ClientConfig, command: str, instance: bool) -> Rows:
    query = config.server_query
    if query is None:
        raise ActionFailed("ServerQuery is not configured")
    commands = [command]
    if not instance:
        target = (
            f"sid={query.server_id}"
            if query.server_id is not None
            else f"port={split_address(config.address)[1]}"
        )
        commands.insert(0, f"use {target}")
    transport = _ssh if query.protocol == "ssh" else _raw
    try:
        async with asyncio.timeout(query.timeout):
            return await transport(query, commands)
    except (OSError, ValueError) as exc:
        raise NetworkError(f"ServerQuery failed ({type(exc).__name__})") from None
