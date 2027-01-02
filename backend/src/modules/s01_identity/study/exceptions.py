"""Study device errors. ``message`` is Arabic and can be shown to the student as it is."""

from ...common.exceptions import PermissionDeniedError, ResourceExistsError
from .schemas import StudyRead


class StudyElsewhereError(ResourceExistsError):
    """Study is active on another device. The student can move it here, and nobody else is told anything."""

    public_detail = "Study is active on another device. Move it here to go on."
    code = "study_on_another_device"
    message = "دراستك مفتوحة على جهاز آخر. انقلها إلى هذا الجهاز لتكمل من آخر عمل محفوظ."

    def __init__(self, state: StudyRead) -> None:
        super().__init__("not the active study device")
        self.extra = {"message": self.message, "study": state.model_dump(mode="json")}


class StudyDeviceChangedError(ResourceExistsError):
    """Another device took the place after this one asked who has it."""

    public_detail = "The active study device changed since it was read."
    code = "study_device_changed"

    def __init__(self, state: StudyRead) -> None:
        super().__init__("moved meanwhile")
        self.extra = {
            "message": "انتقلت دراستك إلى جهاز آخر قبل قليل. تأكّد ثم انقلها مرة ثانية.",
            "study": state.model_dump(mode="json"),
        }


class DeviceNotRegisteredError(ResourceExistsError):
    """Three devices are registered, and this is not one of them."""

    public_detail = "This device is not registered, and there is no place for it. Remove one to study here."
    code = "device_not_registered"
    extra = {"message": "هذا الجهاز غير مسجّل، وعندك 3 أجهزة. أزل جهازًا قديمًا من «أجهزتي» لتدرس من هنا."}


class StudyConfirmationRequiredError(PermissionDeniedError):
    """The password has to be typed again. It is a check and not a ban (D160)."""

    public_detail = "Type the password to go on with study on this device."
    code = "study_confirmation_required"
    extra = {"message": "للتحقّق أنك صاحب الحساب، اكتب كلمة المرور لتكمل من هذا الجهاز."}
