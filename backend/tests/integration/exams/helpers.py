"""A made-up exam, a clock the tests move, and a student with devices. Nothing here comes from a real bank."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from httpx import ASGITransport, AsyncClient, Response

from src.interfaces.main import app
from tests.integration.skeleton.test_students import PASSWORD, add_device, sign_in

EXAMS = "/api/v1/exams"
STUDY = "/api/v1/students/me/study-device"
SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><path d="M0 0L10 10" stroke="#000"/></svg>'


def question(number: int, answer: str = "a", **more: Any) -> dict[str, Any]:
    return {
        "id": f"q{number}",
        "text": f"كم يساوي ${number}+1$؟",
        "options": [
            {"id": letter, "text": f"${number + 1 + shift}$"}
            | ({} if letter == answer else {"why_wrong": f"SECRET WHY {letter}"})
            for shift, letter in enumerate("abcd")
        ],
        "answer": answer,
        "solution": [f"SECRET SOLUTION ${number}+1={number + 1}$"],
        "idea": f"SECRET IDEA {number}",
        "approved_by": "معلّم تجريبي",
        **more,
    }


def release(**more: Any) -> dict[str, Any]:
    """Four questions in an hour. The right ones are a, b, c and d."""
    return {
        "id": "TEST-1",
        "title": "امتحان تجريبي",
        "subject": "الرياضيات",
        "grade": 11,
        "kind": "unit",
        "scope": "الوحدة 1",
        "duration_minutes": 60,
        "questions": [question(1, "a", figure={"svg": SVG}), question(2, "b"), question(3, "c"), question(4, "d")],
        **more,
    }


class Time:
    """The server's clock. It stands still until a test moves it."""

    def __init__(self) -> None:
        self.now = datetime(2026, 12, 29, 9, 0, tzinfo=UTC)

    def pass_(self, *, minutes: float = 0, seconds: float = 0) -> datetime:
        self.now += timedelta(minutes=minutes, seconds=seconds)
        return self.now


class Seat:
    """A student at one device."""

    def __init__(self, client: AsyncClient, csrf: str, time: Time) -> None:
        self.client, self.csrf, self.time = client, csrf, time
        self.sequence = 0
        self.attempt = ""

    async def send(self, method: str, url: str, body: Any = None, operation: UUID | None = None) -> Response:
        headers = {"X-CSRF-Token": self.csrf, "Idempotency-Key": str(operation or uuid4())}
        return await self.client.request(method, f"{EXAMS}{url}", json=body, headers=headers)

    async def get(self, url: str = "") -> Response:
        return await self.client.get(f"{EXAMS}{url}")

    @property
    def at(self) -> str:
        return f"/attempts/{self.attempt}"

    async def start(self, exam: str = "TEST-1", operation: UUID | None = None) -> Response:
        answer = await self.send("POST", f"/{exam}/attempts", None, operation)
        if answer.status_code == 201:
            self.attempt = answer.json()["id"]
        return answer

    async def open(self) -> Response:
        return await self.get(self.at)

    async def here(self, operation: UUID | None = None, **said: Any) -> Response:
        return await self.send("POST", f"{self.at}/presence", said, operation)

    async def choose(self, question: str, option: str, sequence: int | None = None, operation: UUID | None = None) -> Response:
        self.sequence += 1
        body = {"question_id": question, "option_id": option, "sequence": sequence or self.sequence}
        return await self.send("PUT", f"{self.at}/answers", body, operation)

    async def mark(self, question: str, marked: bool = True) -> Response:
        return await self.send("PUT", f"{self.at}/marks", {"question_id": question, "marked": marked})

    async def submit(self, operation: UUID | None = None) -> Response:
        return await self.send("POST", f"{self.at}/submit", None, operation)

    async def study_here(self, password: str | None = PASSWORD, version: int | None = None) -> Response:
        """Move study to this device, as «أجهزتي» does."""
        seen = await self.client.get(STUDY)
        if seen.status_code != 200:
            return seen
        asked = {"version": seen.json()["version"] if version is None else version}
        headers = {"X-CSRF-Token": self.csrf, "Idempotency-Key": str(uuid4())}
        return await self.client.post(STUDY, json=asked | ({"password": password} if password else {}), headers=headers)

    async def take(self, operation: UUID | None = None) -> Response:
        """Move the attempt alone, to where study is."""
        return await self.send("POST", f"{self.at}/move", None, operation)

    async def move(self, operation: UUID | None = None) -> Response:
        """What the web does: the password moves study, and then the attempt follows."""
        moved = await self.study_here()

        return await self.take(operation) if moved.status_code == 200 else moved

    async def result(self) -> Response:
        return await self.get(f"{self.at}/result")

    async def stay(self, minutes: float) -> Response:
        """Connected for so long. It says so every ten seconds, the longest silence that is no lost connection."""
        answer = await self.here()
        for _ in range(round(minutes * 6)):
            self.time.pass_(seconds=10)
            answer = await self.here()
        return answer

    async def leave(self, minutes: float) -> Response:
        """Off the page while connected, which passes the time in three requests."""
        await self.here(away=True)
        self.time.pass_(minutes=minutes)
        return await self.here()


@asynccontextmanager
async def seat(time: Time, username: str = "ahmad_11", device: str | None = "Phone") -> AsyncIterator[Seat]:
    """Sign in from a browser of its own, and register it."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        csrf = await sign_in(client, username)
        if device is not None:
            assert (await add_device(client, csrf, device)).status_code == 201
        yield Seat(client, csrf, time)


def left(answer: Response) -> tuple[float, float]:
    """Seconds of time and of allowance left."""
    clock = answer.json()["clock"]
    return clock["remaining_ms"] / 1000, clock["allowance_left_ms"] / 1000
