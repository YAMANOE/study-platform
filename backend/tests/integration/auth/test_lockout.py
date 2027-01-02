"""Wrong passwords lock the device that typed them, and not the student they were typed for (D282)."""

from asyncio import gather, sleep
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest
from crudauth import get_password_hash_async
from crudauth.ratelimit import MemoryRateLimiterBackend
from crudauth.ratelimit.backends import memory
from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.auth.browser import BROWSER_COOKIE, KNOWN_COOKIE
from src.infrastructure.auth.lockout import CROWDED_SECONDS, DeviceLockout, known_device
from src.infrastructure.auth.setup import auth
from src.modules.s01_identity.user.models import User
from tests.integration.identity.helpers import CODE, Browser
from tests.integration.skeleton.test_students import PASSWORD, register

STUDENT, SISTER = "salma_11", "huda_11"
HOME, SCHOOL = "203.0.113.7", "198.51.100.9"


async def errs(browser: Browser, username: str = STUDENT, times: int = 3) -> None:
    for _ in range(times):
        assert (await browser.sign_in(username, "a wrong one")).status_code == 401


@pytest.fixture
async def tablet(client: AsyncClient, fresh_login_lockout: None) -> Browser:
    """The student's own, signed in once before."""
    await register(client, STUDENT)
    tablet = Browser(client)
    assert (await tablet.sign_in(STUDENT)).status_code == 200

    return tablet


async def test_whoever_tries_the_students_name_locks_only_their_own_device(client: AsyncClient, tablet: Browser):
    stranger = Browser(client)
    await errs(stranger)

    assert (await stranger.sign_in(STUDENT)).status_code == 429
    assert (await tablet.sign_in(STUDENT)).status_code == 200


async def test_a_known_device_has_three_tries_too(client: AsyncClient, tablet: Browser):
    await errs(tablet)

    assert (await tablet.sign_in(STUDENT)).status_code == 429
    assert (await Browser(client).sign_in(STUDENT)).status_code == 200


async def test_a_device_is_known_to_the_accounts_it_signed_in_to_and_no_other(client: AsyncClient, tablet: Browser):
    await register(client, SISTER)
    await errs(Browser(client), SISTER)
    assert (await tablet.sign_in(SISTER)).status_code == 429


@pytest.mark.parametrize("taken", [KNOWN_COOKIE, BROWSER_COOKIE])
async def test_a_part_of_the_cookies_or_a_made_up_one_makes_no_device_known(client: AsyncClient, tablet: Browser, taken: str):
    await errs(Browser(client))
    tablet.cookies[taken] = "0" * 32

    assert (await tablet.sign_in(STUDENT)).status_code == 429


async def test_the_cookie_names_nobody_and_no_script_reads_it(client: AsyncClient, tablet: Browser):
    answer = await tablet.sign_in(STUDENT)
    [left] = [one for one in answer.headers.get_list("set-cookie") if one.startswith(f"{KNOWN_COOKIE}=")]

    assert STUDENT not in left and "HttpOnly" in left and "SameSite=lax" in left


async def test_an_owners_own_device_stays_open_at_the_staff_door(
    client: AsyncClient, test_superuser: dict[str, Any], fresh_login_lockout: None
):
    name, password = test_superuser["username"], test_superuser["password"]
    owner, stranger = Browser(client), Browser(client)

    async def enter(browser: Browser, typed: str) -> int:
        return (await browser.send("POST", "/api/v1/admin/session", data={"username": name, "password": typed})).status_code

    assert await enter(owner, password) == 200
    assert [await enter(stranger, "a wrong one") for _ in range(4)] == [401, 401, 401, 429]

    assert await enter(stranger, password) == 429
    assert await enter(owner, password) == 200


# --- what stands behind: counted by address and by account ------------------------------------------------------------


@pytest.fixture
def lockout() -> DeviceLockout:
    return DeviceLockout(
        MemoryRateLimiterBackend(),
        max_attempts=3,
        account_attempts=6,
        address_attempts=9,
        attempt_window_seconds=900,
        lockout_base_seconds=300,
    )


async def may(lockout: DeviceLockout, address: str, username: str) -> bool:
    return (await lockout.check_and_record(address, username))[0]


async def test_changing_the_address_does_not_give_endless_tries(lockout: DeviceLockout):
    tries = [await may(lockout, f"203.0.113.{one}", STUDENT) for one in range(8)]

    assert tries == [True] * 6 + [False] * 2
    device = known_device.set("the student's own")
    assert await may(lockout, HOME, STUDENT)
    known_device.reset(device)


async def test_changing_the_account_does_not_either(lockout: DeviceLockout):
    tries = [await may(lockout, SCHOOL, f"student_{one}") for one in range(11)]

    assert tries == [True] * 9 + [False] * 2
    assert await may(lockout, HOME, "student_1")


async def test_a_classroom_that_signs_in_rightly_uses_nothing_up(lockout: DeviceLockout):
    for one in range(40):
        assert await may(lockout, SCHOOL, f"student_{one}") and await may(lockout, SCHOOL, f"student_{one}")
        await lockout.check_and_record(SCHOOL, f"student_{one}", success=True)


async def test_an_address_full_of_right_passwords_under_way_waits_seconds(lockout: DeviceLockout):
    for one in range(9):
        assert await may(lockout, SCHOOL, f"student_{one}")

    for _ in range(5):
        assert await lockout.check_and_record(SCHOOL, STUDENT) == (False, 0, CROWDED_SECONDS)
    await lockout.check_and_record(SCHOOL, "student_0", success=True)

    assert await may(lockout, SCHOOL, STUDENT)
    assert await may(lockout, HOME, STUDENT)


async def test_an_address_full_of_wrong_passwords_waits_until_the_window_ends(
    lockout: DeviceLockout, pass_time: Callable[[float], None]
):
    for one in range(9):
        assert await may(lockout, SCHOOL, f"student_{one}")
        await lockout.record_wrong(SCHOOL)
    pass_time(100)

    assert 798 <= await wait_of(lockout, SCHOOL, STUDENT) <= 800
    pass_time(799)
    assert not await may(lockout, SCHOOL, STUDENT)
    pass_time(2)
    assert await may(lockout, SCHOOL, STUDENT)


async def test_a_wrong_password_at_the_door_is_told_from_one_under_way(client: AsyncClient, tablet: Browser, monkeypatch):
    monkeypatch.setattr(auth.runtime.lockout, "address_attempts", 2)
    stranger = Browser(client)
    await errs(stranger, times=2)

    refused = await stranger.sign_in("somebody_else")
    assert refused.status_code == 429 and 800 < int(refused.headers["retry-after"]) <= 900
    assert (await tablet.sign_in(STUDENT)).status_code == 200


async def test_a_right_password_gives_back_its_own_tries_and_not_a_strangers(lockout: DeviceLockout):
    for one in range(5):
        assert await may(lockout, f"203.0.113.{one}", STUDENT)
    assert await may(lockout, HOME, STUDENT)
    await lockout.check_and_record(HOME, STUDENT, success=True)

    assert [await may(lockout, SCHOOL, STUDENT) for _ in range(2)] == [True, False]


@pytest.fixture
def pass_time(monkeypatch: pytest.MonkeyPatch) -> Callable[[float], None]:
    """Moves the clock the counters live by. No key is deleted by hand."""
    clock = SimpleNamespace(now=memory.time.monotonic())
    monkeypatch.setattr(memory, "time", SimpleNamespace(monotonic=lambda: clock.now))

    def move(seconds: float) -> None:
        clock.now += seconds

    return move


async def wait_of(lockout: DeviceLockout, address: str, username: str) -> int:
    return (await lockout.check_and_record(address, username))[2]


async def test_whoever_waited_has_three_tries_again_and_each_lock_is_longer(
    lockout: DeviceLockout, pass_time: Callable[[float], None]
):
    lockout.account_attempts, lockout.address_attempts = 30, 60
    for wait in (300, 600, 1200):
        assert [await may(lockout, HOME, STUDENT) for _ in range(3)] == [True] * 3
        assert await wait_of(lockout, HOME, STUDENT) == wait
        pass_time(wait - 10)
        assert 0 < await wait_of(lockout, HOME, STUDENT) <= 10
        pass_time(11)


async def test_after_the_wait_a_right_password_gets_in_at_once(
    client: AsyncClient, tablet: Browser, pass_time: Callable[[float], None]
):
    new = Browser(client)
    for browser in (tablet, new):
        await errs(browser)
        assert (await browser.sign_in(STUDENT)).status_code == 429
    pass_time(301)

    for browser in (tablet, new):
        assert (await browser.sign_in(STUDENT)).status_code == 200


async def test_a_wide_lock_lasts_a_window_and_then_starts_again(lockout: DeviceLockout, pass_time: Callable[[float], None]):
    """Shorter, and guessing from many addresses would be faster than the window allows."""
    for one in range(6):
        assert await may(lockout, f"203.0.113.{one}", STUDENT)
    assert await wait_of(lockout, SCHOOL, STUDENT) == 900
    pass_time(901)

    assert [await may(lockout, f"203.0.113.{one}", STUDENT) for one in range(7)] == [True] * 6 + [False]


async def test_a_crowd_at_the_same_moment_passes_no_better(lockout: DeviceLockout):
    class Slow(MemoryRateLimiterBackend):
        """Gives way before every step, as a server that is asked does."""

        async def increment(self, *args: Any, **more: Any) -> int:
            await sleep(0)
            return await super().increment(*args, **more)

        async def get_ttl(self, key: str) -> int:
            await sleep(0)
            return await super().get_ttl(key)

    lockout.backend = Slow()
    answers = await gather(*(lockout.check_and_record(HOME, STUDENT) for _ in range(40)))

    assert sum(allowed for allowed, _, _ in answers) == 3
    assert 0 < await wait_of(lockout, HOME, STUDENT) <= 900


async def test_a_changed_password_makes_every_browser_unknown(client: AsyncClient, tablet: Browser, db_session: AsyncSession):
    """Whoever had the old password may have collected marks with it."""
    await errs(Browser(client))
    assert (await tablet.sign_in(STUDENT)).status_code == 200
    hashed = await get_password_hash_async("another one 11")
    await db_session.execute(update(User).where(User.username == STUDENT).values(hashed_password=hashed))
    await db_session.commit()
    db_session.expire_all()

    assert (await tablet.sign_in(STUDENT, "another one 11")).status_code == 429


async def test_the_browser_the_password_was_changed_on_stays_known(client: AsyncClient, tablet: Browser):
    new = "another one 11"
    changed = await tablet.post("/api/v1/auth/change-password", {"current_password": PASSWORD, "new_password": new})
    assert changed.status_code == 200, changed.text
    tablet_of_before = tablet.cookies[KNOWN_COOKIE]
    await errs(Browser(client))

    assert (await Browser(client).sign_in(STUDENT, new)).status_code == 429
    assert (await tablet.sign_in(STUDENT, new)).status_code == 200
    assert tablet.cookies[KNOWN_COOKIE].split(".")[0] == tablet_of_before.split(".")[0]


async def test_the_browser_an_account_was_recovered_on_is_known(client: AsyncClient, tablet: Browser):
    code = (await tablet.post(CODE, {"password": PASSWORD})).json()["recovery_code"]
    await errs(Browser(client))
    phone, new = Browser(client), "another one 11"
    answer = await phone.post("/api/v1/recovery/code", {"username": STUDENT, "recovery_code": code, "new_password": new})
    assert answer.status_code == 200, answer.text

    assert (await Browser(client).sign_in(STUDENT, new)).status_code == 429
    assert (await phone.sign_in(STUDENT, new)).status_code == 200


async def test_a_release_brings_no_old_lock_back(lockout: DeviceLockout, pass_time: Callable[[float], None]):
    """The number behind a release is gone after a while, and the next one must not be one that was used before."""
    await lockout.release(STUDENT)
    pass_time(3600)
    for _ in range(4):
        last = await may(lockout, HOME, STUDENT)
    assert not last
    pass_time(301 if lockout.lockout_max < 3600 else 299)
    await lockout.release(STUDENT)

    assert await may(lockout, HOME, STUDENT)


async def test_a_known_browser_has_three_tries_whichever_name_is_typed(
    client: AsyncClient, tablet: Browser, db_session: AsyncSession
):
    await db_session.execute(update(User).where(User.username == STUDENT).values(email="salma@example.com"))
    await db_session.commit()
    await errs(tablet, times=2)
    await errs(tablet, "salma@example.com", times=1)

    assert (await tablet.sign_in("salma@example.com")).status_code == 429


async def test_the_first_of_two_steps_costs_nothing(lockout: DeviceLockout):
    for _ in range(10):
        assert await may(lockout, HOME, STUDENT)
        await lockout.forget_attempt(HOME, STUDENT)
