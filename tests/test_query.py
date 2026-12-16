import asyncio
from pathlib import Path
from typing import override

import asyncssh
from nonebot.exception import ActionFailed
import pytest

from nonebot.adapters.teamspeak import ClientConfig
from nonebot.adapters.teamspeak.query import _parse, encode, execute


def test_command_escaping() -> None:
    value = "中文\\/ |\a\b\f\n\r\t\v"
    encoded = encode("sendtextmessage", {"msg": value})
    assert encoded == r"sendtextmessage msg=中文\\\/\s\p\a\b\f\n\r\t\v"
    assert _parse(encoded.partition(" ")[2]) == {"msg": value}


def test_unescape_preserves_literal_backslashes() -> None:
    assert _parse("msg=\\\\s\\q\\") == {"msg": "\\s\\q\\"}
    with pytest.raises(ValueError, match="NUL"):
        encode("sendtextmessage", {"msg": "a\0b"})


async def test_raw_query() -> None:
    received: list[bytes] = []

    async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        writer.write(b"TS3\n\rWelcome\n\r")
        for response in (b"", b"", b"clid=1 name=A\\sB|clid=2 name=x\\py\n\r"):
            received.append(await reader.readline())
            writer.write(response + b"error id=0 msg=ok\n\r")
        writer.close()
        await writer.wait_closed()

    async with await asyncio.start_server(serve, "127.0.0.1", 0) as server:
        config = ClientConfig.model_validate(
            {
                "self_id": "demo",
                "address": "localhost:9988",
                "server_query": {
                    "host": "127.0.0.1",
                    "port": server.sockets[0].getsockname()[1],
                    "protocol": "raw",
                    "password": "my secret",
                },
            }
        )
        assert "my secret" not in repr(config)
        assert await execute(config, encode("clientlist", {}, ["uid"]), False) == [
            {"clid": "1", "name": "A B"},
            {"clid": "2", "name": "x|y"},
        ]
    assert received == [
        b"login client_login_name=serveradmin client_login_password=my\\ssecret\n",
        b"use port=9988\n",
        b"clientlist -uid\n",
    ]


async def test_ssh_query(tmp_path: Path) -> None:
    key = asyncssh.generate_private_key("ssh-ed25519")
    received: list[str] = []

    class Server(asyncssh.SSHServer):
        @override
        def begin_auth(self, username: str) -> bool:
            return True

        @override
        def password_auth_supported(self) -> bool:
            return True

        @override
        def validate_password(self, username: str, password: str) -> bool:
            return username == "serveradmin" and password == "my secret"

    async def serve(proc: asyncssh.SSHServerProcess[str]) -> None:
        proc.stdout.write("TS3\nWelcome\n")
        received.append(await proc.stdin.readline())
        proc.stdout.write("error id=2568 msg=denied\n")
        proc.exit(0)

    async with asyncssh.listen(
        "127.0.0.1", 0, server_factory=Server, server_host_keys=[key], process_factory=serve
    ) as server:
        port = server.get_port()
        known = tmp_path / "known_hosts"
        known.write_bytes(f"[127.0.0.1]:{port} ".encode() + key.export_public_key())
        config = ClientConfig.model_validate(
            {
                "self_id": "demo",
                "address": "localhost",
                "server_query": {
                    "host": "127.0.0.1",
                    "port": port,
                    "known_hosts": known,
                    "password": "my secret",
                },
            }
        )
        with pytest.raises(ActionFailed, match="2568"):
            await execute(config, "serverlist", True)
    assert received == ["serverlist\n"]
