import asyncio
from hashlib import sha256
import os
from pathlib import Path
import socket

from pydantic import ValidationError
import pytest
from pytest_mock import MockerFixture

from nonebot import require
from nonebot.adapters.teamspeak.config import ClientConfig, Config, load_identity


@pytest.mark.parametrize(
    "invalid",
    [
        {"self_id": " "},
        {"self_id": "a\nb"},
        {"identity": " "},
        {"identity": "secret", "identity_file": "bot.identity"},
        {"address": "host:65536"},
        {"address": "[::1]extra:9987"},
        {"address": "extra[::1]"},
        {"address": "user@[::1]"},
        {"address": "https://host"},
        {"channel_id": 0},
        {"channelid": 2},
        {"security_level": 21},
        {"connect_timeout": 0},
        {"reconnect_interval": float("inf")},
    ],
)
def test_invalid_client(invalid: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ClientConfig.model_validate({"self_id": "bot", "address": "localhost", **invalid})


@pytest.mark.parametrize(
    "host",
    ["teamspeak", "ts--server:9987", "例子.测试", "ts.example.", "a" * 63, "127.0.0.1", "[::1]"],
)
def test_valid_host(host: str) -> None:
    assert ClientConfig(self_id="bot", address=host).address == host


@pytest.mark.parametrize(
    "host",
    [
        "-bad",
        "bad-",
        "bad_name",
        "a..b",
        "ts.example..",
        "999.0.0.1",
        "123",
        "a" * 64,
        ".".join(["a" * 63] * 4),
    ],
)
def test_invalid_host(host: str) -> None:
    with pytest.raises(ValidationError):
        ClientConfig(self_id="bot", address=host)


def test_client_identity_and_secrets() -> None:
    client = ClientConfig.model_validate(
        {"self_id": "bot", "address": "[::1]:9987", "server_password": "hidden-value"}
    )
    assert "hidden-value" not in repr(client)
    with pytest.raises(ValidationError, match="Duplicate"):
        Config(teamspeak_clients=[client, client])


@pytest.fixture
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    require("nonebot_plugin_localstore")
    import nonebot_plugin_localstore as store

    monkeypatch.chdir(tmp_path)
    directory = tmp_path / "data"
    monkeypatch.setattr(store, "BASE_DATA_DIR", directory)
    return directory


@pytest.mark.parametrize("self_id", ["bot", "../bot", "CON", "a" * 300])
def test_identity_is_private_and_reused(
    data_dir: Path, self_id: str, mocker: MockerFixture
) -> None:
    client = ClientConfig(self_id=self_id, address="localhost")
    generate = mocker.Mock(return_value="identity")
    assert load_identity(client, generate) == "identity"
    assert load_identity(client, generate) == "identity"
    generate.assert_called_once_with(client.security_level)
    assert not Path(".teamspeak").exists()
    path = data_dir / "teamspeak" / f"{sha256(self_id.encode()).hexdigest()}.identity"
    assert path.read_text() == "identity"
    if os.name == "posix":
        assert path.stat().st_mode & 0o077 == 0
        assert path.parent.stat().st_mode & 0o077 == 0


def test_legacy_identity_is_reused_in_place(data_dir: Path, mocker: MockerFixture) -> None:
    path = Path(".teamspeak/bot.identity")
    path.parent.mkdir()
    path.write_text("old")
    client = ClientConfig(self_id="bot", address="localhost")
    generate = mocker.Mock()
    assert load_identity(client, generate) == "old"
    assert not data_dir.exists()
    assert path.read_text() == "old"
    path.write_text("")
    with pytest.raises(ValueError, match="empty"):
        load_identity(client, generate)
    generate.assert_not_called()


@pytest.mark.parametrize("self_id", ["con", "Aux.backup", "COM1", "lpt9.test", "NUL", "prn"])
def test_reserved_names_skip_legacy_lookup(self_id: str, mocker: MockerFixture) -> None:
    from nonebot.adapters.teamspeak import config

    read = mocker.patch.object(config, "_existing_identity")
    assert config._legacy_identity(self_id) is None
    read.assert_not_called()


@pytest.mark.parametrize("self_id", ["console", "COM10", "COM¹", "LPT0", "demo.backup"])
def test_legacy_names_remain_readable(self_id: str, mocker: MockerFixture) -> None:
    from nonebot.adapters.teamspeak import config

    read = mocker.patch.object(config, "_existing_identity", return_value="old")
    assert config._legacy_identity(self_id) == "old"
    read.assert_called_once_with(Path(".teamspeak") / f"{self_id}.identity")


def test_legacy_path_cannot_escape(data_dir: Path, mocker: MockerFixture) -> None:
    Path(".teamspeak").mkdir()
    Path("bot.identity").write_text("outside")
    client = ClientConfig(self_id="../bot", address="localhost")
    assert load_identity(client, mocker.Mock(return_value="new")) == "new"
    assert Path("bot.identity").read_text() == "outside"


def test_configured_identity_does_not_touch_disk(data_dir: Path, mocker: MockerFixture) -> None:
    client = ClientConfig.model_validate(
        {"self_id": "bot", "address": "localhost", "identity": " secret-value "}
    )
    assert "secret-value" not in repr(client)
    generate = mocker.Mock()
    assert load_identity(client, generate) == "secret-value"
    generate.assert_not_called()
    assert not list(Path.cwd().iterdir())


def test_identity_never_overwrites_existing_file(tmp_path: Path) -> None:
    path = tmp_path / "bot.identity"
    client = ClientConfig(self_id="bot", address="localhost", identity_file=path)

    def concurrent_write(level: int) -> str:
        path.write_text("other")
        return "mine"

    assert load_identity(client, concurrent_write) == "other"
    assert path.read_text() == "other"
    path.write_text("")
    with pytest.raises(ValueError, match="empty"):
        load_identity(client, concurrent_write)


@pytest.mark.skipif(os.name != "posix", reason="requires symlinks")
def test_identity_rejects_symlink(tmp_path: Path, mocker: MockerFixture) -> None:
    path = tmp_path / "bot.identity"
    path.symlink_to(tmp_path / "missing")
    client = ClientConfig(self_id="bot", address="localhost", identity_file=path)
    with pytest.raises(ValueError, match="symlink"):
        load_identity(client, mocker.Mock())


@pytest.mark.skipif(os.name != "posix", reason="requires symlinks")
def test_identity_rejects_symlink_directory(tmp_path: Path, mocker: MockerFixture) -> None:
    directory = tmp_path / "link"
    directory.symlink_to(tmp_path, target_is_directory=True)
    client = ClientConfig(
        self_id="bot", address="localhost", identity_file=directory / "bot.identity"
    )
    generate = mocker.Mock()
    with pytest.raises(ValueError, match="directory must not be a symlink"):
        load_identity(client, generate)
    generate.assert_not_called()
    assert not (tmp_path / "bot.identity").exists()


@pytest.mark.skipif(os.name != "posix", reason="requires a character device")
def test_identity_rejects_device(mocker: MockerFixture) -> None:
    client = ClientConfig(self_id="bot", address="localhost", identity_file=Path(os.devnull))
    generate = mocker.Mock()
    with pytest.raises(ValueError, match="Not a regular identity file"):
        load_identity(client, generate)
    generate.assert_not_called()


def test_empty_generated_identity_is_not_saved(tmp_path: Path) -> None:
    path = tmp_path / "bot.identity"
    client = ClientConfig(self_id="bot", address="localhost", identity_file=path)
    with pytest.raises(ValueError, match="Generated identity must not be empty"):
        load_identity(client, lambda level: "  ")
    assert not path.exists()


async def test_direct_dns_empty_result(mocker: MockerFixture) -> None:
    client = ClientConfig(self_id="bot", address="teamspeak", direct=True)
    mocker.patch.object(asyncio.get_running_loop(), "getaddrinfo", return_value=[])
    with pytest.raises(OSError, match="No UDP address for teamspeak"):
        await client.connect_address()


async def test_direct_service_re_resolves_on_reconnect(mocker: MockerFixture) -> None:
    client = ClientConfig(self_id="bot", address="teamspeak:10087", direct=True)
    resolve = mocker.patch.object(
        asyncio.get_running_loop(),
        "getaddrinfo",
        side_effect=[
            [(socket.AF_INET, socket.SOCK_DGRAM, 17, "", (ip, 10087))]
            for ip in ("172.18.0.2", "172.18.0.7")
        ],
    )
    assert await client.connect_address() == "172.18.0.2:10087"
    assert await client.connect_address() == "172.18.0.7:10087"
    resolve.assert_awaited_with("teamspeak", 10087, type=socket.SOCK_DGRAM)


async def test_direct_dns_failure_does_not_fall_back_to_nickname(mocker: MockerFixture) -> None:
    client = ClientConfig(self_id="bot", address="teamspeak", direct=True)
    mocker.patch.object(asyncio.get_running_loop(), "getaddrinfo", side_effect=socket.gaierror)
    with pytest.raises(socket.gaierror):
        await client.connect_address()


@pytest.mark.parametrize(
    ("address", "direct", "expected"),
    [
        ("127.0.0.1", True, "127.0.0.1:9987"),
        ("[::1]:10087", True, "[::1]:10087"),
        ("voice.example.com", False, "voice.example.com"),
    ],
)
async def test_connect_address(address: str, direct: bool, expected: str) -> None:
    client = ClientConfig(self_id="bot", address=address, direct=direct)
    assert await client.connect_address() == expected
