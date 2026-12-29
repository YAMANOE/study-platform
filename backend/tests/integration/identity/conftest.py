import pytest

from src.infrastructure.auth.setup import auth


@pytest.fixture(autouse=True)
async def no_open_sessions() -> None:
    """Sessions live in this process while account ids start again in every test: leave none of an earlier one's."""
    storage = auth.sessions.storage
    for account_id in range(1, 6):
        for handle in await storage.get_user_sessions(account_id):
            await storage.delete(handle, user_id=account_id)
