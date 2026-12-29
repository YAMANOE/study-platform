"""Progress errors."""

from ..common.exceptions import ResourceNotFoundError


class MistakeNotFoundError(ResourceNotFoundError):
    """Also for another student's card, and for one that a correction took away."""

    public_detail = "No such mistake."
    code = "mistake_not_found"
