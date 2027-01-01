"""Whether the caller may see who students are: name, username, phone and email.

The two owners alone (D277). Everyone else sees a student's number, whatever permissions their role holds. When roles are
designed the owners may put it in one, and this is the place to ask that role.
"""

from typing import Annotated

from fastapi import Depends

from ....infrastructure.auth.deps import CurrentPrincipalDep


def _named(principal: CurrentPrincipalDep) -> bool:
    return principal.is_superuser


NamedDep = Annotated[bool, Depends(_named)]
