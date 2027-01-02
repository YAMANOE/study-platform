from ..common.exceptions import PermissionDeniedError


class NotStaffError(PermissionDeniedError):
    """The account is a student's, or one that holds no permission."""

    public_detail = "This account is not one of the staff."
    code = "not_staff"

    def __init__(self, account_id: int) -> None:
        super().__init__(f"account {account_id} holds no permission")
        self.extra = {"message": "هذا الحساب ليس ضمن فريق العمل."}
