"""The sign-in lockout falls on the device that erred, and not on the account it was tried on (D282).

crudauth's own counts by address and by name, so anybody who types a student's name wrong a few times locks that
student out. Here three budgets stand apart:

- a device that signed in to this account before has one of its own, which nobody else's tries use up;
- any other device shares one with whoever tries the same account from the same address;
- all those others together have a wide one for each account and for each address, against guessing from many places.
"""

from contextvars import ContextVar
from dataclasses import dataclass

from crudauth.ratelimit import LockoutPolicy
from crudauth.ratelimit.constants import LOCKOUT_NAMESPACE
from crudauth.utils import canonical_identifier, client_ip_key

from ..logging import get_logger

logger = get_logger()

known_device: ContextVar[str | None] = ContextVar("known_device", default=None)
"""The mark of the device a password is being checked for, when it signed in to the same account before."""


@dataclass(frozen=True)
class _Budget:
    key: str
    tries: int


class DeviceLockout(LockoutPolicy):
    """crudauth's policy with these budgets. ``max_attempts`` is what one device has.

    As there, a limiter that does not answer refuses the sign-in.
    """

    def __init__(self, *args: object, account_attempts: int, address_attempts: int, **more: object) -> None:
        super().__init__(*args, **more)  # type: ignore[arg-type]
        self.account_attempts = account_attempts
        self.address_attempts = address_attempts

    def _budgets(self, ip_address: str, username: str) -> tuple[_Budget, *tuple[_Budget, ...]]:
        """What this try is counted against, the device's own first."""
        if (device := known_device.get()) is not None:
            return (_Budget(f"device:{device}", self.max_attempts),)
        ip, user = client_ip_key(ip_address), canonical_identifier(username)

        return (
            _Budget(f"pair:{ip}:{user}", self.max_attempts),
            _Budget(f"user:{user}", self.account_attempts),
            _Budget(f"ip:{ip}", self.address_attempts),
        )

    async def check_and_record(self, ip_address: str, username: str, success: bool = False) -> tuple[bool, int | None, int]:
        """Count a try and say whether it may go on: ``(allowed, tries left, seconds to wait)``."""
        budgets = self._budgets(ip_address, username)
        try:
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
            over = [one for one, of in zip(budgets, left, strict=True) if of < 0]
            if not over:
                return True, min(left), 0

            return False, 0, max([await self._lock(one, own=one is budgets[0]) for one in over])
        except Exception as error:
            logger.warning(f"The sign-in lockout could not count: {type(error).__name__}")
            return (True, None, 0) if self.fail_open else (False, 0, self.lockout_base)

    async def _lock(self, budget: _Budget, *, own: bool) -> int:
        """Lock one budget, and answer for how long. Only a device's own grows longer each time: with the wide ones,
        whoever goes on trying would keep everybody else out for longer."""
        seconds = self.lockout_base
        if own:
            rounds = f"{LOCKOUT_NAMESPACE}:rounds:{budget.key}"
            seconds = min(seconds * 2 ** (await self.backend.get_count(rounds) or 0), self.lockout_max)
            await self.backend.increment_and_refresh_ttl(rounds, 1, max(seconds, self.round_retention))
        await self.backend.increment(f"{LOCKOUT_NAMESPACE}:lock:{budget.key}", 1, seconds)

        return seconds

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
            for one in self._budgets(ip_address, username):
                await self._give_back(one, 1)
        except Exception as error:
            logger.warning(f"The sign-in lockout could not take a try back: {type(error).__name__}")
