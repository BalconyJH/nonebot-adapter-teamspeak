from nonebug import NONEBOT_INIT_KWARGS, NONEBOT_START_LIFESPAN
import pytest


def pytest_configure(config: pytest.Config) -> None:
    config.stash[NONEBOT_INIT_KWARGS] = {"driver": "~none", "_env_file": ()}
    # Connection and live tests manage their own driver lifespan.
    config.stash[NONEBOT_START_LIFESPAN] = False
