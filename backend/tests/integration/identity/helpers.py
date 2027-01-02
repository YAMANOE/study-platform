"""One student on several browsers at once, each with its own cookies, over one client."""

from typing import Any
from uuid import UUID, uuid4

from httpx import AsyncClient, Response

from tests.fixtures.accounts import reset_password_budget
from tests.integration.skeleton.test_students import PASSWORD

ME = "/api/v1/students/me"
DEVICES, SESSIONS, STUDY, CODE = f"{ME}/devices", f"{ME}/sessions", f"{ME}/study-device", f"{ME}/recovery-code"
PHONE_AGENT = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36"
)


class Browser:
    """A browser: its cookies are its own, and are sent by hand so that several can ask at the same moment."""

    def __init__(self, client: AsyncClient, agent: str = "") -> None:
        self.client, self.agent, self.csrf = client, agent, ""
        self.cookies: dict[str, str] = {}

    async def sign_in(self, username: str = "ahmad_11", password: str = PASSWORD) -> Response:
        answer = await self.send("POST", "/api/v1/auth/login", data={"username": username, "password": password})
        if answer.status_code == 200:
            self.csrf = answer.json()["csrf_token"]
            await reset_password_budget(answer.json()["id"])

        return answer

    async def sign_in_as_staff(self, username: str, password: str) -> None:
        """By the administration's own door."""
        answer = await self.send("POST", "/api/v1/admin/session", data={"username": username, "password": password})
        assert answer.status_code == 200, answer.text
        self.csrf = answer.json()["csrf_token"]

    async def send(self, method: str, url: str, operation: UUID | None = None, **more: Any) -> Response:
        headers = {"User-Agent": self.agent, **more.pop("headers", {})}
        if method != "GET":
            headers |= {"X-CSRF-Token": self.csrf, "Idempotency-Key": str(operation or uuid4())}
        if self.cookies:
            headers["Cookie"] = "; ".join(f"{name}={value}" for name, value in self.cookies.items())
        self.client.cookies.clear()
        answer = await self.client.request(method, url, headers=headers, **more)
        for name, value in answer.cookies.items():
            self.cookies[name] = value
        for gone in (one for one in answer.headers.get_list("set-cookie") if "Max-Age=0" in one):
            self.cookies.pop(gone.split("=")[0], None)
        self.client.cookies.clear()

        return answer

    async def get(self, url: str, **params: Any) -> Response:
        return await self.send("GET", url, params=params)

    async def post(self, url: str, body: Any = None, operation: UUID | None = None) -> Response:
        return await self.send("POST", url, operation, json=body)

    async def put(self, url: str, body: Any, operation: UUID | None = None) -> Response:
        return await self.send("PUT", url, operation, json=body)

    async def study(self) -> dict[str, Any]:
        return dict((await self.get(STUDY)).json())

    async def move_here(self, version: int | None = None, password: str | None = None) -> Response:
        seen = (await self.study())["version"] if version is None else version

        return await self.post(STUDY, {"version": seen, **({"password": password} if password else {})})


async def signed_in(client: AsyncClient, username: str = "ahmad_11", agent: str = "") -> Browser:
    browser = Browser(client, agent)
    assert (await browser.sign_in(username)).status_code == 200

    return browser
