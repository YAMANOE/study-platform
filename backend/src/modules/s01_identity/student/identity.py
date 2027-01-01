"""Whether the caller may see who students are (D277). Everyone else sees numbers."""

from typing import Annotated

from fastapi import Depends

from ....infrastructure.auth.deps import CurrentPermissionsDep
from .permissions import StudentPermission


def _named(permissions: CurrentPermissionsDep) -> bool:
    return StudentPermission.IDENTITY in permissions


NamedDep = Annotated[bool, Depends(_named)]
