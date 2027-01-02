"""The sign-in lockout falls on the device that erred, and not on the account it was tried on (D282).

crudauth's own counts by address and by name, so anybody who types a student's name wrong a few times locks that
student out. Here three budgets stand apart:

- a device that signed in to this account before has one of its own, which nobody else's tries use up;
- any other device shares one with whoever tries the same account from the same address;
- all those others together have a wide one for each account and for each address, against guessing from many places.

An address is never locked. A sign-in takes one of its places until the password proves right, so a school at the bell can
fill them without an error: whoever finds none waits seconds, and until the window ends only when wrong passwords filled them.
"""

import secrets
from contextvars import ContextVar
from dataclasses import dataclass

from crudauth.ratelimit import LockoutPolicy
from crudauth.ratelimit.constants import LOCKOUT_NAMESPACE
from crudauth.utils import canonical_identifier, client_ip_key

from ..logging import get_logger

logger = get_logger()

known_device: ContextVar[str | None] = ContextVar("known_device", default=None)
"""The mark of the device a password is being checked for, when it signed in to the same account before."""


CROWDED_SECONDS = 5


@dataclass(frozen=True)
class _Budget:
    key: str
    tries: int
    address: bool = False


class DeviceLockout(LockoutPolicy):
    """crudauth's policy with these budgets. ``max_attempts`` is what one device has.

    As there, a limiter that does not answer refuses the sign-in.
    """

    def __init__(self, *args: object, account_attempts: int, address_attempts: int, **more: object) -> None:
        super().__init__(*args, **more)  # type: ignore[arg-type]
        self.account_attempts = account_attempts
        self.address_attempts = address_attempts

    async def _budgets(self, ip_address: str, username: str) -> tuple[_Budget, *tuple[_Budget, ...]]:
        """What this try is counted against, the device's own first."""
        user = canonical_identifier(username)
        freed = await self.backend.get_count(f"{LOCKOUT_NAMESPACE}:freed:{user}") or 0
        if (device := known_device.get()) is not None:
            return (_Budget(f"device:{device}:{freed}", self.max_attempts),)
        ip = client_ip_key(ip_address)

        return (
            _Budget(f"pair:{ip}:{user}:{freed}", self.max_attempts),
            _Budget(f"user:{user}", self.account_attempts),
            _Budget(f"ip:{ip}", self.address_attempts, address=True),
        )

    async def check_and_record(self, ip_address: str, username: str, success: bool = False) -> tuple[bool, int | None, int]:
        """Count a try and say whether it may go on: ``(allowed, tries left, seconds to wait)``."""
        try:
            budgets = await self._budgets(ip_address, username)
            if success:
                await self._forgive(*budgets)
                return True, None, 0

            waits = [await self.backend.get_ttl(f"{LOCKOUT_NAMESPACE}:lock:{one.key}") for one in budgets]
            if max(waits) > 0:
                return False, 0, max(waits)

            left = [
                one.tries - await self.backend.increment(f"{LOCKOUT_NAMESPACE}:{one.key}", 1, self.attempt_window)
                for one in budgets
            ]
            over = [(one, of) for one, of in zip(budgets, left, strict=True) if of < 0]
            if not over:
                return True, min(left), 0
            if (address := next((one for one, _ in over if one.address), None)) is not None:
                # No password is looked at, so the try costs nobody anything.
                for one in budgets:
                    await self._give_back(one, 1)
                return False, 0, await self._until_there_is_room(address)

            return False, 0, max([await self._lock(one, first=of == -1, own=one is budgets[0]) for one, of in over])
        except Exception as error:
            logger.warning(f"The sign-in lockout could not count: {type(error).__name__}")
            return (True, None, 0) if self.fail_open else (False, 0, self.lockout_base)

    async def _until_there_is_room(self, address: _Budget) -> int:
        wrong = await self.backend.get_count(f"{LOCKOUT_NAMESPACE}:wrong:{address.key}") or 0
        if wrong < address.tries:
            return CROWDED_SECONDS

        return max(await self.backend.get_ttl(f"{LOCKOUT_NAMESPACE}:{address.key}"), 1)

    async def record_wrong(self, ip_address: str) -> None:
        """A password that was looked at and is wrong. It decides nothing but how long the next ones are told to wait."""
        if known_device.get() is not None:
            return
        try:
            key = f"{LOCKOUT_NAMESPACE}:wrong:ip:{client_ip_key(ip_address)}"
            await self.backend.increment(key, 1, self.attempt_window)
        except Exception as error:
            logger.warning(f"The sign-in lockout could not count: {type(error).__name__}")

    async def _lock(self, budget: _Budget, *, first: bool, own: bool) -> int:
        """Lock one budget, and answer for how long. Its count ends with the lock, so that whoever waited starts again.

        Until then the count stays over, and a crowd of tries at the same moment passes no better than one. Only a
        device's own lock grows longer each time: with the wide ones, whoever goes on trying would keep everybody else
        out for longer. Those last a whole window, or guessing from many places would be faster than the window allows.
        """
        count, seconds = f"{LOCKOUT_NAMESPACE}:{budget.key}", self.attempt_window
        if not first:
            return max(await self.backend.get_ttl(count), 1)
        if own:
            rounds = f"{LOCKOUT_NAMESPACE}:rounds:{budget.key}"
            seconds = min(self.lockout_base * 2 ** (await self.backend.get_count(rounds) or 0), self.lockout_max)
            await self.backend.increment_and_refresh_ttl(rounds, 1, max(seconds, self.round_retention))
        await self.backend.increment_and_refresh_ttl(count, 0, seconds)
        await self.backend.increment(f"{LOCKOUT_NAMESPACE}:lock:{budget.key}", 1, seconds)

        return seconds

    async def release(self, username: str) -> None:
        """Free an account by hand: its own lock, and that of every device that typed this name, known or not.

        Nothing lists those devices, so their budgets carry a number that this changes: they all start again. The number
        outlives every count made before it, and it grows by chance, so that the next release after it is gone does not
        bring back a number used before. What an address used up stays, because it is not the account's.

        Raises:
            Exception: The limiter did not answer.
        """
        user = canonical_identifier(username)
        outlives = max(self.attempt_window, self.lockout_max, self.round_retention) + self.lockout_base
        await self.backend.increment(f"{LOCKOUT_NAMESPACE}:freed:{user}", 1 + secrets.randbelow(2**40), outlives)
        for key in (f"user:{user}", f"lock:user:{user}"):
            await self.backend.delete(f"{LOCKOUT_NAMESPACE}:{key}")

    async def _forgive(self, own: _Budget, *wide: _Budget) -> None:
        """A right password: the device starts again, and the wide budgets get back what it took. Others' tries stay."""
        key = f"{LOCKOUT_NAMESPACE}:{own.key}"
        taken = await self.backend.get_count(key) or 0
        deleted = await self.backend.delete(key)
        await self.backend.delete(f"{LOCKOUT_NAMESPACE}:rounds:{own.key}")
        if deleted and taken:
            for one in wide:
                await self._give_back(one, taken)

    async def _give_back(self, budget: _Budget, tries: int) -> None:
        key = f"{LOCKOUT_NAMESPACE}:{budget.key}"
        # One whose window closed since has nothing to get back.
        if (await self.backend.get_count(key) or 0) >= tries:
            await self.backend.increment(key, -tries, self.attempt_window)

    async def forget_attempt(self, ip_address: str, username: str) -> None:
        """Take back the one try of a right password that is only the first of two steps."""
        try:
            for one in await self._budgets(ip_address, username):
                await self._give_back(one, 1)
        except Exception as error:
            logger.warning(f"The sign-in lockout could not take a try back: {type(error).__name__}")
