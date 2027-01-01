"""Wrong passwords lock the device that typed them, and not the student they were typed for (D282)."""

import pytest
from crudauth.ratelimit import MemoryRateLimiterBackend
from httpx import AsyncClient

from src.infrastructure.auth.browser import BROWSER_COOKIE, KNOWN_COOKIE
from src.infrastructure.auth.lockout import DeviceLockout, known_device
from tests.integration.identity.helpers import Browser
from tests.integration.skeleton.test_students import register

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


# --- what stands behind: counted by address and by account ------------------------------------------------------------


@pytest.fixture
def lockout() -> DeviceLockout:
    return DeviceLockout(
        MemoryRateLimiterBackend(), max_attempts=3, account_attempts=6, address_attempts=9, lockout_base_seconds=300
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


async def test_a_right_password_gives_back_its_own_tries_and_not_a_strangers(lockout: DeviceLockout):
    for one in range(5):
        assert await may(lockout, f"203.0.113.{one}", STUDENT)
    assert await may(lockout, HOME, STUDENT)
    await lockout.check_and_record(HOME, STUDENT, success=True)

    assert [await may(lockout, SCHOOL, STUDENT) for _ in range(2)] == [True, False]


async def test_each_lock_of_a_device_is_longer(lockout: DeviceLockout):
    waits = []
    for _ in range(2):
        for _ in range(3):
            assert await may(lockout, HOME, STUDENT)
        waits.append((await lockout.check_and_record(HOME, STUDENT))[2])
        for key in (f"pair:{HOME}:{STUDENT}", f"lock:pair:{HOME}:{STUDENT}", f"user:{STUDENT}"):
            await lockout.backend.delete(f"login:{key}")

    assert waits == [300, 600]


async def test_the_first_of_two_steps_costs_nothing(lockout: DeviceLockout):
    for _ in range(10):
        assert await may(lockout, HOME, STUDENT)
        await lockout.forget_attempt(HOME, STUDENT)
