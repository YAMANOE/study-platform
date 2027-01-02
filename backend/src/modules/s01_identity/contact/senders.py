"""How a code reaches a phone or a mailbox.

A real provider is one class here: ``ready`` that answers true, and ``send`` that delivers. Nothing else changes.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from sqlalchemy import select

from ....infrastructure.config.settings import EnvironmentOption, settings
from ....infrastructure.database.session import local_session
from ....infrastructure.handover import hand_over
from ....infrastructure.logging import get_logger
from .constants import Channel
from .exceptions import ChannelUnavailableError
from .models import DevelopmentMessage

logger = get_logger()

DEVELOPMENT_ENVIRONMENTS = (EnvironmentOption.DEVELOPMENT, EnvironmentOption.LOCAL)

open_session = local_session
"""Where the development sender writes. The tests put their own database here."""


@dataclass(frozen=True)
class CodeMessage:
    """One code on its way. Its ``repr`` shows neither the code nor the address, so no log line can by accident."""

    channel: Channel
    destination: str = field(repr=False)
    code: str = field(repr=False)


class CodeSender(ABC):
    @abstractmethod
    def ready(self) -> bool:
        """Whether it can send now. Asked before anything is stored."""

    @abstractmethod
    async def send(self, message: CodeMessage) -> None:
        """Deliver one message, or raise."""


def in_development() -> bool:
    return settings.ENVIRONMENT in DEVELOPMENT_ENVIRONMENTS


class DevelopmentSender(CodeSender):
    """Writes the code to the log and to ``development_message``. It sends nothing to anyone."""

    def ready(self) -> bool:
        return in_development()

    async def send(self, message: CodeMessage) -> None:
        if not self.ready():
            raise ChannelUnavailableError("the development sender works only in development")

        async with open_session() as db:
            db.add(DevelopmentMessage(message.channel.value, message.destination, message.code))
            await db.commit()
        logger.info(f"DEVELOPMENT ONLY, nothing was sent. Code by {message.channel.value}: {message.code}")


class WhatsAppProviderSender(CodeSender):
    """NOT IMPLEMENTED. No provider is chosen, and the choice is the owner's."""

    def ready(self) -> bool:
        return False

    async def send(self, message: CodeMessage) -> None:
        raise NotImplementedError("no WhatsApp provider is chosen")


class EmailProviderSender(CodeSender):
    """NOT IMPLEMENTED. No provider is chosen, and the choice is the owner's."""

    def ready(self) -> bool:
        return False

    async def send(self, message: CodeMessage) -> None:
        raise NotImplementedError("no email provider is chosen")


def sender_for(channel: Channel) -> CodeSender:
    """The sender the settings name for a channel.

    Raises:
        ChannelUnavailableError: It cannot send.
    """
    named, provider = {
        Channel.WHATSAPP: (settings.SIGNUP_WHATSAPP_SENDER, WhatsAppProviderSender),
        Channel.EMAIL: (settings.SIGNUP_EMAIL_SENDER, EmailProviderSender),
    }[channel]
    sender = DevelopmentSender() if named == "development" else provider()
    if not sender.ready():
        raise ChannelUnavailableError(f"no sender for {channel.value}")

    return sender


async def _deliver(message: CodeMessage) -> None:
    try:
        await sender_for(message.channel).send(message)
    except Exception as error:
        # The type alone: a provider's message can quote the number, and a traceback the request.
        logger.error(f"A code by {message.channel.value} was not delivered: {type(error).__name__}")


def deliver(message: CodeMessage) -> None:
    """Send after the answer, so the answer takes no longer when a provider is slow. The student can ask again."""
    hand_over(_deliver(message), name=f"code:{message.channel.value}")


async def last_development_code(destination: str) -> str | None:
    """The newest code "sent" to an address, for a test or a person at a development machine.

    Raises:
        ChannelUnavailableError: This is no development environment.
    """
    if not in_development():
        raise ChannelUnavailableError("codes can be read only in development")

    async with open_session() as db:
        code: str | None = await db.scalar(
            select(DevelopmentMessage.code)
            .where(DevelopmentMessage.destination == destination)
            .order_by(DevelopmentMessage.id.desc())
            .limit(1)
        )

    return code
